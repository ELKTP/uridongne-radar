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

MAX_PER_HOST, MAX_TOTAL = 3, 30
NIGHT = (23, 7)


def plan(tasks: list[dict], stopped: set[str], per_host: int = MAX_PER_HOST,
         total: int = MAX_TOTAL) -> list[tuple[dict, dict]]:
    """이번에 열 (과제, 주소) 목록. 차단된 호스트는 빼고, 호스트당·전체 쪽수를 넘기지 않는다."""
    out, seen, count = [], set(), {}
    for task in sorted(tasks, key=lambda t: t["created_at"]):
        for entry in (task.get("result") or {}).get("urls") or []:
            host = mt.host_of(entry.get("url") or "")
            if entry.get("reason") != dw.DEFERRED or entry["url"] in seen or host in stopped:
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
                  if u.get("reason") == dw.DEFERRED)
    print(f"미뤄 둔 기관 누리집 주소 {waiting}건 중 이번에 {len(todo)}건을 엽니다. "
          f"예상 비용 최대 ${len(todo) * dw.EST_PER_PAGE:.2f}. 차단되어 멈춘 호스트 {len(stopped)}곳")
    if args.dry_run or not todo:
        for _, entry in todo:
            print("  ", entry["url"])
        return 0

    spots = {s["id"]: s for s in db.select_all("spot", "*")}
    press, cands = dw.press_domains(), cd.open_candidates()
    system, template = llm.load_prompt(dw.KIND)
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
                    .eq("url", url).eq("exclude_reason", dw.DEFERRED).execute()
                if why and why.startswith("차단 응답"):
                    stopped.add(host)
                    table("review_task").insert({
                        "kind": "blocked_host", "target_type": "host", "target_id": host,
                        "title": f"차단 응답: {host} (이 과제를 닫을 때까지 자동으로 열지 않음)"}).execute()
                continue
            pages += 1
            count, cost, rallies = dw.extract_page(spot, dw.spot_words(spot), url, text, system=system,
                                                   template=template, press=press, cands=cands, today=today)
            usd += cost
            found += count
            results.setdefault(task["id"], {})[url] = rallies[0]["reason"] if rallies else None
            mark({"exclude_reason": "본인 PC 에서 열어 처리함"}).eq("channel", dw.CHANNEL) \
                .eq("url", url).eq("exclude_reason", dw.DEFERRED).execute()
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

    print(f"끝. 원문 {pages}쪽, 언급 {found}건, 닫은 과제 {closed}건, 추정 비용 ${usd:.4f}")
    judge_candidates.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
