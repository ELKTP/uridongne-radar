"""공공 API 7종을 수집해 항목으로 넣고, 종료된 항목을 만료 처리한다.

실행: python -m collector.jobs.collect_apis            전체 (요청 약 100건 + 처음 보는 행사의 상세, 5~25분)
      python -m collector.jobs.collect_apis --dry-run   DB 에 쓰지 않고 건수만 본다
      python -m collector.jobs.collect_apis --cache     받아 둔 응답(tmp/api_cache)으로 실행 (개발용)
      python -m collector.jobs.collect_apis --stale-hours 20   마지막 성공이 20시간보다 오래된 출처만 (PC 하루 작업)

API 는 전체 목록을 주므로, 매일의 수집과 최초 구축(2025-07 이후의 과거분)이 같은 작업이다.
기관 누리집에 접속하지 않으므로 GitHub Actions 에서 돈다.
GitHub 의 해외 서버에서는 공공기관 서버에 연결이 안 되는 날이 잦다(2026-12-17~22 ConnectTimeout).
그래서 PC 하루 작업이 --stale-hours 로 못 받은 출처만 국내 회선에서 다시 받는다.
끝 코드: 못 받은 출처가 있어도 마지막 성공이 STALE_ALERT_HOURS 안이면 0 (일시적 실패로 실패 알림을 보내지 않는다).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter

from collector.common import config
from collector.sources import (gg_culture, gov_benefit, kcisa_culture, local_welfare, sejong_perform, seoul_culture,
                               seoul_reservation, std_data, tour_festival)
from collector.sources._fetch import api_fetcher

# 순서가 뜻이 있다: 뒤의 출처는 앞의 출처에 이미 있는 행사를 대조해 뺀다.
SOURCES = [seoul_culture, seoul_reservation, sejong_perform, tour_festival, kcisa_culture, gg_culture,
           *std_data.SOURCES, gov_benefit, local_welfare]
CACHE_DIR = config.ROOT / "tmp" / "api_cache"
STALE_ALERT_HOURS = 48


def hours_since_success(ids: list[str]) -> dict[str, float | None]:
    """출처별 마지막 성공에서 지난 시간. 성공한 적이 없으면 None."""
    from datetime import datetime, timezone
    from collector.common import db
    now = datetime.now(timezone.utc)
    rows = db.client().table("source").select("id,last_success_at").in_("id", ids).execute().data
    got = {r["id"]: r["last_success_at"] for r in rows}
    return {i: (now - datetime.fromisoformat(got[i])).total_seconds() / 3600 if got.get(i) else None for i in ids}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cache", action="store_true")
    ap.add_argument("--only", default="", help="이 출처만 (쉼표로 여러 개). 예: api-tourapi")
    ap.add_argument("--stale-hours", type=float, default=0, help="마지막 성공이 이 시간보다 오래된 출처만")
    args = ap.parse_args()

    config.load_env()
    today = config.today_kst()
    failed = 0

    only = {x for x in args.only.split(",") if x}
    queue = [m for m in SOURCES if not only or m.SOURCE_ID in only]
    if args.stale_hours:
        age = hours_since_success([m.SOURCE_ID for m in queue])
        queue = [m for m in queue if age[m.SOURCE_ID] is None or age[m.SOURCE_ID] > args.stale_hours]
        print(f"마지막 성공이 {args.stale_hours:g}시간보다 오래된 출처 {len(queue)}곳: {[m.SOURCE_ID for m in queue]}")
    failed_ids: list[str] = []
    retried: set[str] = set()
    for module in queue:                      # 실패한 출처는 맨 뒤에 다시 넣어 한 번만 더 시도한다
        sid = module.SOURCE_ID
        try:
            cache_file = CACHE_DIR / f"{sid}.json"
            if args.cache:
                rows = json.loads(cache_file.read_text(encoding="utf-8"))
            else:
                fetcher = api_fetcher(sid)
                try:
                    if hasattr(module, "fetch_new"):   # 상세를 따로 불러야 하는 출처: 처음 보는 글만 받는다
                        from collector.common import db
                        known = {r["external_id"] for r in db.select_all("item", "external_id", source_id=sid)}
                        # 받아 봤지만 넣지 않기로 한 글(원문 주소 없음, 다른 출처와 겹침)도 다시 받지 않는다.
                        known |= {r["target_id"] for r in db.select_all("status_log", "target_id", target_type=f"skip:{sid}")}
                        rows = module.fetch_new(fetcher, known)
                        if not args.dry_run:
                            from collector.pipeline import store
                            moved = store.sync_dates(sid, getattr(module.fetch_new, "listed", {}))
                            print(f"    이미 넣은 글 가운데 기간이 바뀐 것 {moved}건을 고침")
                    else:
                        rows = module.fetch(fetcher)
                finally:
                    fetcher.close()
                if config.run_env() == "pc":
                    CACHE_DIR.mkdir(parents=True, exist_ok=True)
                    cache_file.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")

            drafts = [d for d in (module.normalize(r, today=today) for r in rows) if d]
            if hasattr(module, "prepare") and not args.dry_run:
                from collector.common import db
                before = len(drafts)
                drafts = module.prepare(
                    drafts, db.select_all("place", "id,region_id,name,lat,lng,coord_source"),
                    [i for i in db.select_all("item", "region_id,source_id,title,start_date,end_date,state,verify_level")
                     if i["state"] in ("active", "changed")])
                print(f"    다른 출처에 이미 있어 뺀 것 {before - len(drafts)}건")
            if hasattr(module, "fetch_new") and not args.dry_run and not args.cache:
                from collector.common import db
                kept = {d["external_id"] for d in drafts}
                passed = [{"target_type": f"skip:{sid}", "target_id": i, "to_state": "skipped",
                           "basis": "원문 주소가 없거나 다른 출처에 이미 있음", "decided_by": "rule"}
                          for i in sorted({module.row_id(r) for r in rows} - kept) if i]
                if passed:
                    db.upsert_plain("status_log", passed)
            states = Counter(d["state"] for d in drafts)
            print(f"[{sid}] 받은 행 {len(rows)}건 → 항목 {len(drafts)}건 "
                  f"(진행·예정 {states['active']}, 만료 {states['expired']})")
            if not args.dry_run:
                from collector.pipeline import store
                print("   ", store.save_drafts(sid, drafts))
        except Exception as e:  # 한 출처가 실패해도 나머지는 수집한다
            # 응답 지연·연결 끊김은 다른 출처를 다 돈 뒤 한 번 더 시도한다. 차단 응답(403·429)은 다시 시도하지 않는다.
            blocked = any(word in str(e) for word in ("403", "429", "차단", "Blocked"))
            if sid not in retried and not blocked and not args.cache:
                retried.add(sid)
                queue.append(module)
                print(f"[{sid}] 받지 못함, 끝에 한 번 더 시도: {type(e).__name__}")
                continue
            failed += 1
            failed_ids.append(sid)
            print(f"[{sid}] 실패: {type(e).__name__}: {e}")

    if not args.dry_run:
        from collector.pipeline import store
        print(f"만료 처리 {store.expire(today)}건")
    if not failed_ids or args.dry_run or args.cache:
        return 1 if failed else 0
    # 일시적 실패는 알리지 않는다. 마지막 성공이 오래된 출처가 있을 때만 실패로 끝낸다(GitHub 이 실패 메일을 보냄).
    age = hours_since_success(failed_ids)
    stale = [i for i in failed_ids if age[i] is None or age[i] > STALE_ALERT_HOURS]
    for i in failed_ids:
        print(f"    {i}: 마지막 성공 {'없음' if age[i] is None else f'{age[i]:.0f}시간 전'}")
    if stale:
        print(f"{STALE_ALERT_HOURS}시간 넘게 받지 못한 출처: {stale}")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
