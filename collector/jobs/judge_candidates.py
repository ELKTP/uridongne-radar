"""대조와 판정 (docs/04 6~7장). 무료: DB 만 읽고 쓴다. LLM 을 부르지 않는다.

    python -m collector.jobs.judge_candidates --dry-run     바꿀 내용만 보여 준다
    python -m collector.jobs.judge_candidates

1. 같은 행사로 보이는 후보를 하나로 합친다 (같은 spot·같은 시작일·같은 이름).
2. 후보가 이미 있는 '공지확인' 항목과 같은 행사면 언급을 그 항목에 잇는다.
3. 나머지는 규칙(judge.py)으로 판정한다: 공지 확인불가(항목으로 싣기) / 보류 / 제외.
후보와 언급은 지우지 않는다. 상태만 바꾸고 바꾼 기록을 status_log 에 남긴다.
"""

from __future__ import annotations

import argparse
import sys
import uuid
from collections import Counter
from datetime import date

from collector.common import config, db
from collector.pipeline import candidates as cd
from collector.pipeline import judge as jd
from collector.pipeline import manual
from collector.pipeline import mentions as mt
from collector.pipeline import official as of

PUBLIC_SPACE = ("광장", "공원", "문화시설")     # 이런 spot 의 후보는 '민간 행사(공공 공간)' 으로 싣는다
STATUS = {jd.Verdict.UNCONFIRMED: "promoted", jd.Verdict.HOLD: "hold", jd.Verdict.EXCLUDED: "excluded"}


def to_judge(rows: list[dict], spot_id: str) -> list[jd.Mention]:
    """DB 의 언급을 판정 규칙의 입력으로 바꾼다. 장소는 spot 단위로 본다(언급마다 spot 이름이 원문에 있다)."""
    keys = cd.cluster_keys(rows)
    return [jd.Mention(id=m["id"], channel=m["channel"], author_key=m.get("author_hash"),
                       cluster_key=keys[m["id"]], is_press=m["is_press"],
                       event_date=date.fromisoformat(m["event_date"]) if m["event_date"] else None,
                       place_key=spot_id, exclude_reason=m.get("exclude_reason")) for m in rows]


def match_item(cand: dict, items: list[dict]) -> dict | None:
    """이 후보와 같은 행사인 '공지확인' 항목: 이름이 같고 기간이 겹친다."""
    for i in items:
        if i["region_id"] == cand["region_id"] and cd.same_name(i["title"], cand["name_norm"]) and \
                cd.overlaps(cand["start_date"], cand["end_date"], i["start_date"], i["end_date"]):
            return i
    return None


def agreed(values: list[str | None]) -> str | None:
    """둘 이상이 일치하는 값 가운데 가장 많은 것. 없으면 None (확인되지 않음)."""
    top = Counter(v for v in values if v).most_common(1)
    return top[0][0] if top and top[0][1] >= 2 else None


def item_row(cand: dict, rows: list[dict], count: int, spot: dict, places: list[dict]) -> dict:
    """'공지 확인불가' 로 실을 항목. 언급들이 일치하는 값만 채운다 (docs/04 7.3)."""
    place = next((p for p in places if p["name"] == spot["name"]), None)
    notes = [e for e in cand.get("trace_log") or [] if e.get("title")]
    row = {"region_id": cand["region_id"], "external_id": f"candidate:{cand['id']}",
           "category": "private_public_space" if spot.get("type") in PUBLIC_SPACE else "private_private_space",
           "title": cd.best_title(cand), "start_date": cand["start_date"],
           "end_date": agreed([e.get("end_date") for e in notes]),
           "place_id": place["id"] if place else None,
           "place_text": agreed([m.get("place_text") for m in rows]) or spot["name"],
           "spot_id": spot["id"], "verify_level": "unconfirmed", "state": "active",
           "mention_count": count}
    row["unknown_fields"] = manual.unknown_of(row)
    return row


def run(dry_run: bool = False, say=print) -> Counter:
    today = config.today_kst()
    table = db.client().table
    done: Counter = Counter()
    cands = sorted(db.select_all("candidate", "*"), key=lambda c: c["created_at"])
    by_cand: dict[str, list[dict]] = {}
    for m in db.select_all("mention", "*"):
        if m["candidate_id"]:
            by_cand.setdefault(m["candidate_id"], []).append(m)
    items = [i for i in db.select_all(
        "item", "id,region_id,title,start_date,end_date,verify_level,state,category,mention_count")
        if i["category"] != "benefit" and i["state"] in ("active", "changed", "hidden")]
    official = [i for i in items if i["verify_level"] == "confirmed" and i["state"] != "hidden"]
    spots = {s["id"]: s for s in db.select_all("spot", "*")}
    places = db.select_all("place", "id,name", region_id=config.REGION_ID)

    def log(cand: dict, to: str, basis: str) -> None:
        say(f"  {cand['status']} → {to}: {cd.best_title(cand)} ({cand['start_date']}) — {basis}")
        done[to] += 1
        if not dry_run:
            table("status_log").insert({"target_type": "candidate", "target_id": cand["id"],
                                        "from_state": cand["status"], "to_state": to, "basis": basis,
                                        "decided_by": "rule"}).execute()

    def update(cand: dict, **patch) -> None:
        cand.update(patch)
        if not dry_run:
            table("candidate").update({**patch, "updated_at": config.now_kst().isoformat(timespec="seconds")}) \
                .eq("id", cand["id"]).execute()

    def hide_own(cand: dict, basis: str) -> None:
        own = cd.noted(cand, "own_item")
        if own and not dry_run:
            table("item").update({"state": "hidden"}).eq("id", own).neq("state", "hidden").execute()
            table("status_log").insert({"target_type": "item", "target_id": own, "to_state": "hidden",
                                        "basis": basis, "decided_by": "rule"}).execute()

    # 1. 같은 행사로 보이는 후보를 합친다 (먼저 만든 쪽으로)
    live: list[dict] = []
    for c in cands:
        if cd.merged_into(c) or c["status"] == "needs_review":
            continue
        keep = cd.find(live, c["spot_id"], c["name_norm"], c["start_date"])
        if not keep:
            live.append(c)
            continue
        moved = by_cand.pop(c["id"], [])
        by_cand.setdefault(keep["id"], []).extend(moved)
        titles = [e for e in c.get("trace_log") or [] if e.get("title")]
        log(c, "excluded", f"같은 행사로 보여 합침 → {cd.best_title(keep)}")
        if not dry_run and moved:
            table("mention").update({"candidate_id": keep["id"]}).eq("candidate_id", c["id"]).execute()
        update(keep, trace_log=[*(keep.get("trace_log") or []), *titles])
        update(c, status="excluded", trace_log=[*(c.get("trace_log") or []), {"merged_into": keep["id"]}])

    for c in live:
        rows = by_cand.get(c["id"], [])
        spot = spots.get(c["spot_id"] or "")
        last = c["end_date"] or c["start_date"]
        if not spot or not rows or (last and last < today.isoformat() and c["status"] != "promoted"):
            if c["status"] in ("new", "hold"):
                log(c, "excluded", "셀 수 있는 언급이 없거나 지난 행사")
                update(c, status="excluded")
            continue
        j = jd.judge(to_judge(rows, spot["id"]), today=today,
                     hold_started=date.fromisoformat(h) if (h := cd.noted(c, "hold_started")) else None)

        # 2. 이미 있는 공지확인 항목과 같은 행사인가
        hit = match_item(c, official)
        if hit:
            if cd.noted(c, "item_id") != hit["id"]:
                log(c, "promoted", f"공지확인 항목과 같은 행사: {hit['title']}")
                hide_own(c, "주최 측 공지를 찾아 공지확인 항목으로 대체")
                update(c, status="promoted", independent_count=j.independent_count, hold_until=None,
                       trace_log=[*(c.get("trace_log") or []), {"item_id": hit["id"]}])
            if not dry_run:
                table("mention").update({"item_id": hit["id"]}).eq("candidate_id", c["id"]).execute()
                if hit["mention_count"] != j.independent_count:
                    table("item").update({"mention_count": j.independent_count}).eq("id", hit["id"]).execute()
            continue

        # 3. 규칙 판정
        to = STATUS[j.verdict]
        if j.verdict is jd.Verdict.UNCONFIRMED:
            row = item_row(c, rows, j.independent_count, spot, places)
            own = cd.noted(c, "own_item")
            if not own:
                own = str(uuid.uuid4())
                log(c, to, f"{j.reason} → '공지 확인불가' 항목으로 실음")
                if not dry_run:
                    lead = sorted(rows, key=lambda m: (not m["is_press"], m["created_at"]))[0]
                    table("item").insert({"id": own, **row}).execute()
                    table("item_link").insert({"item_id": own, "url": lead["url"], "role": "latest"}).execute()
                    table("field_evidence").insert([
                        {"item_id": own, "field": f, "value": row[f], "mention_id": lead["id"],
                         "evidence_count": j.independent_count, "method": "rule"}
                        for f in ("title", "start_date", "place_text") if row.get(f)]).execute()
                    table("review_task").insert({
                        "kind": "trace_official", "target_type": "candidate", "target_id": c["id"],
                        "title": f"주최 측 공지 찾기: {row['title']}"[:200], "due_on": c["start_date"],
                        "result": {"urls": [{"url": m["url"], "title": row["title"],
                                             "reason": "근거가 된 언급"} for m in rows[:8]]}}).execute()
                update(c, status=to, independent_count=j.independent_count, hold_until=None,
                       trace_log=[*(c.get("trace_log") or []), {"own_item": own}])
            elif not dry_run:
                table("item").update({"mention_count": j.independent_count, "state": "active"}) \
                    .eq("id", own).execute()
            if not dry_run:
                table("mention").update({"item_id": own}).eq("candidate_id", c["id"]).execute()
            continue
        patch = {"status": to, "independent_count": j.independent_count,
                 "hold_until": j.hold_until.isoformat() if j.hold_until else None}
        if j.verdict is jd.Verdict.HOLD and not cd.noted(c, "hold_started"):
            patch["trace_log"] = [*(c.get("trace_log") or []), {"hold_started": today.isoformat()}]
        if c["status"] != to:
            log(c, to, j.reason)
            hide_own(c, "근거 언급이 기준에 못 미치게 됨")
        if any(c.get(k) != v for k, v in patch.items()):
            update(c, **patch)
    suggest_hosts(by_cand, {c["id"]: c for c in cands}, spots, dry_run, say, done)
    return done


def suggest_hosts(by_cand: dict, cands: dict, spots: dict, dry_run: bool, say, done: Counter) -> None:
    """같은 spot 의 행사를 3번 이상 알려 준 누리집을 '공식 채널인지 확인' 과제로 올린다 (docs/04 11장)."""
    from collector.jobs import discover_web as dw
    known = dw.official_hosts() | {t["target_id"] for t in db.select_all("review_task", "target_id,target_type")
                                   if t["target_type"] == "host"}
    never = set(dw.press_domains()) | set(dw.listed("blocked_domains.txt")) | set(dw.listed("lead_domains.txt"))
    pairs = [(mt.host_of(m["url"]), cands[cid]["spot_id"], m["url"])
             for cid, rows in by_cand.items() if cid in cands for m in rows if m.get("url")]
    for host, spot_id, urls in of.repeat_hosts(
            pairs, lambda h: h in known or h in mt.MULTI_AUTHOR or dw.in_hosts(h, never)):
        name = spots.get(spot_id, {}).get("name", spot_id)
        say(f"  자주 나오는 누리집: {host} ({name}, {len(urls)}건) → 공식 채널인지 확인 과제")
        done["host"] += 1
        if not dry_run:
            db.client().table("review_task").insert({
                "kind": "manual_check", "target_type": "host", "target_id": host,
                "title": f"공식 채널인지 확인: {host} ({name}의 행사를 {len(urls)}번 알려 줌)",
                "result": {"spot_id": spot_id, "urls": [
                    {"url": u, "title": u, "reason": "이 누리집에서 찾은 글"} for u in urls[:8]]}}).execute()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    config.load_env()
    print("대조·판정" + (" (바꾸지 않고 보기만)" if args.dry_run else ""))
    done = run(args.dry_run)
    print("끝.", ", ".join(f"{k} {v}건" for k, v in done.items()) or "바뀐 것 없음")
    return 0


if __name__ == "__main__":
    sys.exit(main())
