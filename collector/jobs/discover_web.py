"""웹 검색 탐색 (유료 호출): 검색 → 결과 원문 다시 가져오기 → 언급 추출 → 저장.

    python -m collector.jobs.discover_web --dry-run            검색어와 예상 비용만 (호출 없음)
    python -m collector.jobs.discover_web --spot insadong      spot 하나만
    python -m collector.jobs.discover_web                      운영 중인 spot 전부

검색 1회에 약 0.015달러(검색 0.01 + 토큰), 원문 1쪽의 추출에 약 0.003달러.
기사와 검색 결과의 본문은 저장하지 않는다. 주소, 추출한 값, 본문 해시, 유사도 지문만 남긴다.
원문을 가져올 수 없는 주소(robots 불허·미확인, 차단, 오류)는 사람 확인 과제로 보낸다.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from datetime import datetime
from difflib import SequenceMatcher

from collector.common import config, db, llm
from collector.common.http import Fetcher, HostBlocked, RobotsDisallowed
from collector.discover import web_search
from collector.pipeline import mentions as mt
from collector.pipeline.extract import squash

CHANNEL = "web_search"
KIND = "extract-mention"
EST_PER_SEARCH, EST_PER_PAGE = 0.015, 0.003
SAME_NAME = 0.6            # 같은 spot·같은 시작일에서 이름이 이만큼 비슷하면 같은 후보로 묶는다


def press_domains() -> set[str]:
    lines = (config.SEED_DIR / "press_domains.txt").read_text(encoding="utf-8").splitlines()
    return {ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")}


def spot_words(spot: dict) -> list[str]:
    """글이 이 spot 을 가리키는지 볼 때 쓰는 이름들. '삼청동·북촌' 은 둘로, '경복궁 일대' 는 '경복궁' 으로."""
    names = [w for part in spot["name"].split("·") for w in [part.replace("일대", "").strip()] if w]
    return names + [a for a in spot["aliases"] if a not in names]


def at_spot(ev: mt.Event, words: list[str]) -> bool:
    """행사의 이름이나 장소 표기에 spot 의 이름이 글자 그대로 들어 있는가."""
    where = squash(ev.values.get("title", "") + ev.values.get("place_text", ""))
    return any(squash(w) in where for w in words)


def official_hosts() -> set[str]:
    """감시 목록에 있는 공식 채널의 호스트. 이곳의 글은 언급이 아니라 공지 경로로 다룬다."""
    return {mt.host_of(s["url"]) for s in db.select_all("source", "url") if s.get("url")}


def fetch_text(fetcher: Fetcher, url: str) -> tuple[str | None, str | None]:
    """(읽을 글, 가져오지 못한 사유)"""
    try:
        resp = fetcher.get(url, kind="web")
    except RobotsDisallowed as e:
        return None, f"자동 열람 불허 또는 미확인 ({e})"
    except HostBlocked as e:
        return None, f"차단 응답 ({e})"
    except RuntimeError:
        return None, "요청 실패"
    if resp.status_code != 200:
        return None, f"응답 {resp.status_code}"
    if "html" not in resp.headers.get("content-type", ""):
        return None, "웹 문서가 아님 (첨부 파일 등)"
    text = mt.page_text(resp.text)
    return (text, None) if len(text) >= 200 else (None, "읽을 글이 거의 없음 (화면을 스크립트로 그리는 누리집 등)")


def find_candidate(cands: list[dict], spot_id: str, ev: mt.Event) -> dict | None:
    name = squash(ev.values["title"]).lower()
    for c in cands:
        if c["spot_id"] == spot_id and c["start_date"] == ev.values.get("start_date") and \
                SequenceMatcher(None, c["name_norm"], name).ratio() >= SAME_NAME:
            return c
    return None


def save_event(spot: dict, url: str, text: str, ev: mt.Event, press: set[str], cands: list[dict]) -> str:
    """언급 1건을 저장한다. 셀 수 있는 언급이면 후보에 묶는다. 화면에 찍을 한 줄을 돌려준다."""
    table = db.client().table
    candidate_id = None
    if not ev.exclude_reason:
        cand = find_candidate(cands, spot["id"], ev)
        if not cand:
            cand = table("candidate").insert({
                "region_id": spot["region_id"], "name_norm": squash(ev.values["title"]).lower(),
                "start_date": ev.values.get("start_date"), "end_date": ev.values.get("end_date"),
                "place_text": ev.values.get("place_text"), "spot_id": spot["id"]}).execute().data[0]
            cands.append(cand)
        candidate_id = cand["id"]
    digest = hashlib.sha256((text + "#" + ev.values["title"]).encode()).hexdigest()
    table("mention").upsert({
        "channel": CHANNEL, "url": url, "author_hash": mt.author_hash(url), "body_hash": digest,
        "simhash": mt.simhash(text), "event_date": ev.values.get("start_date"),
        "place_text": ev.values.get("place_text"), "is_press": mt.is_press(url, press),
        "candidate_id": candidate_id, "exclude_reason": ev.exclude_reason,
    }, on_conflict="channel,url,body_hash", ignore_duplicates=True).execute()
    return (f"      언급: {ev.values['title'][:30]} / {ev.values.get('start_date', '-')} / "
            f"{ev.values.get('place_text', '-')[:20]}"
            + (f"  → 세지 않음: {ev.exclude_reason}" if ev.exclude_reason else "  → 후보"))


def save_empty(url: str, key: str, reason: str) -> None:
    """행사 언급이 없거나 가져오지 못한 주소. 다음에 다시 열지 않도록 표시만 남긴다."""
    db.client().table("mention").upsert({
        "channel": CHANNEL, "url": url, "author_hash": mt.author_hash(url),
        "body_hash": hashlib.sha256(key.encode()).hexdigest(), "exclude_reason": reason,
    }, on_conflict="channel,url,body_hash", ignore_duplicates=True).execute()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--spot", default="")
    ap.add_argument("--force", action="store_true", help="오늘 이미 탐색한 spot 도 다시")
    ap.add_argument("--max-queries", type=int, default=3, help="spot 하나의 검색어 수")
    ap.add_argument("--max-pages", type=int, default=5, help="검색어 하나에서 열어 볼 주소 수")
    args = ap.parse_args()
    config.load_env()
    today = config.today_kst()

    spots = [s for s in db.select_all("spot", "*", status="active") if not args.spot or s["id"] == args.spot]
    if not args.force:                          # 오늘 이미 탐색한 spot 은 건너뛴다
        spots = [s for s in spots if not s["last_discovered_at"] or
                 datetime.fromisoformat(s["last_discovered_at"]).astimezone(config.KST).date() != today]
    spots.sort(key=lambda s: ("상중하".index(s["grade"]), s["id"]))
    plan = [(s, q) for s in spots for q in web_search.queries(s["name"], today)[: args.max_queries]]
    worst = len(plan) * (EST_PER_SEARCH + args.max_pages * EST_PER_PAGE)
    print(f"spot {len(spots)}곳, 검색 {len(plan)}회, 원문 최대 {len(plan) * args.max_pages}쪽. "
          f"예상 비용 최대 ${worst:.2f}. 이번 달 검색 {web_search.used_this_month()}/{web_search.cap()}회, "
          f"LLM ${llm.spent_this_month():.2f}/${llm.cap_usd():.2f}")
    if args.dry_run or not plan:
        for s, q in plan:
            print("  ", s["id"], "|", q)
        return 0

    press, official = press_domains(), official_hosts()
    blocked = web_search.blocked_domains()
    fetcher = Fetcher(source_id=None)
    system, template = llm.load_prompt(KIND)
    known = {m["url"] for m in db.select_all("mention", "url", channel=CHANNEL)}
    cands = [c for c in db.select_all("candidate", "*") if c["status"] in ("new", "hold")]
    total = {"usd": 0.0, "search": 0, "page": 0, "mention": 0, "cand": len(cands), "manual": 0}
    table = db.client().table
    try:
        for spot in spots:
            label = ", ".join([spot["name"], *spot["aliases"]])
            unread: list[dict] = []
            for _, query in [p for p in plan if p[0]["id"] == spot["id"]]:
                picked, found, usd = web_search.search(query, label, today)
                words = spot_words(spot)
                total["usd"] += usd
                total["search"] += 1
                fresh = [p for p in picked if p["url"] not in known][: args.max_pages]
                print(f"[{spot['name']}] {query} → 결과 {len(found)}건, 고른 것 {len(picked)}건, 새 주소 {len(fresh)}건")
                skipped = sorted({mt.host_of(u) for u in found} - {mt.host_of(p["url"]) for p in picked})
                if skipped:
                    print("    고르지 않은 곳:", ", ".join(skipped))
                for p in fresh:
                    known.add(p["url"])
                    host = mt.host_of(p["url"])
                    if any(host == d or host.endswith("." + d) for d in blocked):
                        save_empty(p["url"], p["url"], "언급의 출처로 쓰지 않는 누리집")
                        print(f"    × {host}: 쓰지 않는 누리집")
                        continue
                    if host in official:
                        why = "감시 목록의 공식 채널 글 (공지이므로 '새 항목 입력'으로 넣음)"
                        unread.append({"url": p["url"], "title": p["title"], "reason": why})
                        save_empty(p["url"], p["url"], "감시 목록의 공식 채널 (공지 경로로 처리)")
                        print(f"    → {mt.host_of(p['url'])}: 공식 채널, 사람 확인으로")
                        continue
                    text, why = fetch_text(fetcher, p["url"])
                    if text is None:
                        unread.append({"url": p["url"], "title": p["title"], "reason": why})
                        save_empty(p["url"], p["url"], f"원문을 가져오지 못함: {why}")
                        print(f"    × {mt.host_of(p['url'])}: {why}")
                        continue
                    total["page"] += 1
                    user = llm.fill(template, {
                        "웹 검색 | 뉴스 | 블로그 | 인스타그램 | X | 사용자 제보": "웹 검색",
                        "작성일 또는 알 수 없음": "알 수 없음", "spot 이름": spot["name"], "글 본문": text})
                    reply = llm.call(KIND, "light", system, user)
                    total["usd"] += reply.usd
                    events = mt.check_mention(llm.parse_json(reply.text), text, today=today)
                    print(f"    ○ {mt.host_of(p['url'])}: 행사 {len(events or [])}건"
                          + (" (답의 양식이 깨짐)" if events is None else ""))
                    if not events:
                        save_empty(p["url"], text, "행사 언급 없음" if events is not None else "추출 실패")
                        continue
                    for ev in events:
                        if not ev.exclude_reason and not at_spot(ev, words):
                            ev.exclude_reason = "탐색한 장소의 행사인지 확인되지 않음"
                        total["mention"] += 1
                        print(save_event(spot, p["url"], text, ev, press, cands))
                        if ev.rally:
                            unread.append({"url": p["url"], "title": ev.values["title"],
                                           "reason": "집회 성격으로 보임"})
            if unread:
                total["manual"] += len(unread)
                table("review_task").insert({
                    "kind": "manual_check", "target_type": "spot", "target_id": spot["id"],
                    "title": f"검색 결과 원문 확인: {spot['name']} ({len(unread)}건)",
                    "result": {"urls": unread}}).execute()
            table("spot").update({"last_discovered_at": config.now_kst().isoformat(timespec="seconds")}) \
                .eq("id", spot["id"]).execute()
    except (web_search.SearchCapReached, llm.CapReached) as e:
        table("review_task").insert({"kind": "cap_reached", "title": str(e)[:200]}).execute()
        print("중단:", e)
        return 1
    finally:
        fetcher.close()

    print(f"끝. 검색 {total['search']}회, 원문 {total['page']}쪽, 언급 {total['mention']}건, "
          f"새 후보 {len(cands) - total['cand']}개, 사람 확인으로 보낸 주소 {total['manual']}건, "
          f"이번 실행 추정 비용 ${total['usd']:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
