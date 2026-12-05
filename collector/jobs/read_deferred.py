"""정기 실행이 미뤄 둔 기관 누리집의 글을 본인 PC 에서 자동으로 연다 (유료: 쪽당 약 0.003달러).

    python -m collector.jobs.read_deferred --dry-run     열 주소만 보여 준다 (요청·호출 없음)
    python -m collector.jobs.read_deferred

정기 실행(Actions)은 기관 누리집에 접속하지 않고 주소만 사람 확인 과제에 적어 둔다.
이 작업이 그 주소를 본인 PC 의 한 회선에서 열어 언급을 뽑고, 다 처리한 과제는 닫는다.

기관 누리집에 부담을 주거나 차단되지 않도록 지키는 것:
  - 수집기 이름과 연락처를 밝히고, robots.txt 가 허용한 주소만 연다 (요청 도구가 맡는다)
  - 한 호스트에 3초 이상 간격, 한 번 실행에 호스트당 3쪽·전체 30쪽까지만
  - 밤(23시~7시)에는 쉰다
  - 한 번 연 주소는 다시 열지 않는다. 실패한 주소도 다시 시도하지 않고 사람 확인에 남긴다
  - 차단 응답을 받으면 그 호스트는 그 뒤로 열지 않는다. 사람이 '차단 응답' 과제를 닫을 때까지다
"""

from __future__ import annotations

import argparse
import sys

from collector.common import config, db, llm
from collector.common.http import Fetcher
from collector.jobs import discover_web as dw
from collector.jobs import judge_candidates
from collector.pipeline import candidates as cd
from collector.pipeline import mentions as mt
from collector.pipeline import official as of

MAX_PER_HOST, MAX_TOTAL = 3, 30
REASONS = (dw.DEFERRED, dw.OFFICIAL)
NOTICE_KIND = "extract-notice"
EST_NOTICE = 0.01          # 공식 채널 글 1쪽 (걸리면 상위 모델로 한 번 더 봐서 최대 0.06달러)
NIGHT = (23, 7)


def plan(tasks: list[dict], stopped: set[str], per_host: int = MAX_PER_HOST,
         total: int = MAX_TOTAL) -> list[tuple[dict, dict]]:
    """이번에 열 (과제, 주소) 목록. 차단된 호스트는 빼고, 호스트당·전체 쪽수를 넘기지 않는다."""
    out, seen, count = [], set(), {}
    for task in sorted(tasks, key=lambda t: t["created_at"]):
        for entry in (task.get("result") or {}).get("urls") or []:
            host = mt.host_of(entry.get("url") or "")
            if entry.get("reason") not in REASONS or entry["url"] in seen or host in stopped:
                continue
            if count.get(host, 0) >= per_host or len(out) >= total:
                continue
            seen.add(entry["url"])
            count[host] = count.get(host, 0) + 1
            out.append((task, entry))
    return out


def left_after(task: dict, results: dict[str, str | None]) -> list[dict]:
    """처리한 뒤 과제에 남길 주소. 잘 읽은 주소는 빼고, 못 읽은 주소는 사유를 바꿔 남긴다."""
    left = []
    for entry in (task.get("result") or {}).get("urls") or []:
        if entry.get("url") not in results:
            left.append(entry)
        elif results[entry["url"]]:
            left.append({**entry, "reason": results[entry["url"]]})
    return left


def read_notice(source: dict | None, spot: dict, url: str, title: str, text: str, today,
                items: list[dict], places: list[dict]) -> tuple[str | None, float, int]:
    """공식 채널의 글 한 쪽을 공지로 읽는다. (사람에게 남길 사유 또는 None, 추정 비용, 새 항목 수)"""
    if not source:
        return "감시 목록에서 이 누리집의 채널을 찾지 못함", 0.0, 0
    system, template = llm.load_prompt(NOTICE_KIND)
    user = llm.fill(template, {"기관명": source["org"], "채널명": source["name"], "제목": title,
                               "게시일": "", "주소": url, "본문 텍스트": text,
                               "첨부 파일명": "없음", "첨부에서 추출한 텍스트": ""})
    words, cost = dw.spot_words(spot), 0.0
    checked, category, problems = None, "", []
    for tier in ("light", "strong"):
        reply = llm.call(NOTICE_KIND, tier, system, user)
        cost += reply.usd
        data = llm.parse_json(reply.text)
        checked, category, problems = of.accept(data, text, words, today)
        one = isinstance(data, dict) and isinstance(data.get("items"), list) and len(data["items"]) == 1
        if checked or not one:                  # 행사 하나를 읽었는데 검사에 걸린 글만 상위 모델로 한 번 더 본다
            break
    if not checked:
        print(f"    △ {mt.host_of(url)}: 자동으로 넣지 않음 — {' / '.join(problems)[:80]}")
        return "자동 추출에서 걸림: " + " / ".join(problems)[:300], cost, 0
    same = of.same_item(checked.values, items)
    if same:
        print(f"    = {mt.host_of(url)}: 이미 있는 항목과 같은 행사 — {same['title'][:30]}")
        return None, cost, 0
    # 글이 탐색한 spot 을 가리키면 그 spot 의 지역으로 넣는다 (서울시 누리집의 글이 다른 구의 광장 행사일 수 있다).
    region_id = spot["region_id"] if of.at_words(checked.values, words) else source["region_id"]
    item_id = of.save(source, url, category, checked, spot,
                      [p for p in places if p["region_id"] == region_id], region_id)
    items.append({"id": item_id, "title": checked.values["title"], "start_date": checked.values["start_date"],
                  "end_date": checked.values.get("end_date"), "state": "active", "category": category})
    print(f"    ● {mt.host_of(url)}: 공지확인 항목으로 넣음 — {checked.values['title'][:30]}")
    return None, cost, 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--night", action="store_true", help="밤에도 실행 (시험할 때만)")
    args = ap.parse_args()
    config.load_env()
    if config.run_env() != "pc":
        print("이 작업은 본인 PC 에서만 돕니다.")
        return 1
    hour = config.now_kst().hour
    if not args.night and not args.dry_run and (hour >= NIGHT[0] or hour < NIGHT[1]):
        print("밤(23시~7시)에는 기관 누리집을 열지 않습니다. 아침에 다시 실행하세요.")
        return 0

    table = db.client().table
    tasks = [t for t in db.select_all("review_task", "*", kind="manual_check", status="open")
             if t.get("target_type") == "spot"]
    stopped = {t["target_id"] for t in db.select_all("review_task", "target_id,status", kind="blocked_host")
               if t["status"] == "open"}
    todo = plan(tasks, stopped)
    waiting = sum(1 for t in tasks for u in (t.get("result") or {}).get("urls") or []
                  if u.get("reason") in REASONS)
    print(f"미뤄 둔 기관 누리집 주소 {waiting}건 중 이번에 {len(todo)}건을 엽니다. "
          f"예상 비용 약 ${sum(EST_NOTICE if e['reason'] == dw.OFFICIAL else dw.EST_PER_PAGE for _, e in todo):.2f}. "
          f"차단되어 멈춘 호스트 {len(stopped)}곳")
    if args.dry_run or not todo:
        for _, entry in todo:
            print("  ", entry["url"])
        return 0

    spots = {s["id"]: s for s in db.select_all("spot", "*")}
    press, cands = dw.press_domains(), cd.open_candidates()
    system, template = llm.load_prompt(dw.KIND)
    sources, places = dw.official_sources(), db.select_all("place", "id,name,region_id")
    items = [i for i in db.select_all("item", "id,title,start_date,end_date,state,category")
             if i["category"] != "benefit" and i["state"] in ("active", "changed")]
    made = 0
    today = config.today_kst()
    fetcher = Fetcher(source_id=None)
    results: dict[str, dict[str, str | None]] = {}       # 과제 id → {주소: 남길 사유 또는 None}
    usd, pages, found = 0.0, 0, 0
    try:
        for task, entry in todo:
            url, host = entry["url"], mt.host_of(entry["url"])
            spot = spots.get(task["target_id"])
            if not spot or host in stopped:
                continue
            text, why = dw.fetch_text(fetcher, url)
            mark = table("mention").update
            if text is None:
                print(f"    × {host}: {why}")
                results.setdefault(task["id"], {})[url] = f"PC 에서도 열지 못함: {why}"
                mark({"exclude_reason": f"원문을 가져오지 못함: {why}"}).eq("channel", dw.CHANNEL) \
                    .eq("url", url).in_("exclude_reason", REASONS).execute()
                if why and why.startswith("차단 응답"):
                    stopped.add(host)                  # 과제는 요청 도구가 만든다
                continue
            pages += 1
            if entry["reason"] == dw.OFFICIAL:
                source = next((s for h, s in sources.items() if dw.in_hosts(host, [h])), None)
                why, cost, new = read_notice(source, spot, url, entry.get("title") or "", text,
                                             today, items, places)
                usd += cost
                made += new
                results.setdefault(task["id"], {})[url] = why
                mark({"exclude_reason": "본인 PC 에서 공지로 읽음" + (f": {why}" if why else "")}) \
                    .eq("channel", dw.CHANNEL).eq("url", url).in_("exclude_reason", REASONS).execute()
                continue
            count, cost, rallies = dw.extract_page(spot, dw.spot_words(spot), url, text, system=system,
                                                   template=template, press=press, cands=cands, today=today)
            usd += cost
            found += count
            results.setdefault(task["id"], {})[url] = rallies[0]["reason"] if rallies else None
            mark({"exclude_reason": "본인 PC 에서 열어 처리함"}).eq("channel", dw.CHANNEL) \
                .eq("url", url).in_("exclude_reason", REASONS).execute()
    except llm.CapReached as e:
        table("review_task").insert({"kind": "cap_reached", "title": str(e)[:200]}).execute()
        print("중단:", e)
    finally:
        fetcher.close()
        closed = 0
        for task in tasks:
            if task["id"] not in results:
                continue
            left = left_after(task, results[task["id"]])
            patch = {"result": {**task["result"], "urls": left}}
            if not left:
                patch |= {"status": "done", "done_at": config.now_kst().isoformat(timespec="seconds"),
                          "result": {**task["result"], "note": "본인 PC 에서 자동으로 처리함"}}
                closed += 1
            table("review_task").update(patch).eq("id", task["id"]).execute()

    print(f"끝. 원문 {pages}쪽, 새 공지확인 항목 {made}건, 언급 {found}건, 닫은 과제 {closed}건, 추정 비용 ${usd:.4f}")
    judge_candidates.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
