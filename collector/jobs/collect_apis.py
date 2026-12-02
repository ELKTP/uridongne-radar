"""공공 API 4종을 수집해 항목으로 넣고, 종료된 항목을 만료 처리한다.

실행: python -m collector.jobs.collect_apis            전체 (요청 약 65건, 4분쯤)
      python -m collector.jobs.collect_apis --dry-run   DB 에 쓰지 않고 건수만 본다
      python -m collector.jobs.collect_apis --cache     받아 둔 응답(tmp/api_cache)으로 실행 (개발용)

API 는 전체 목록을 주므로, 매일의 수집과 최초 구축(2025-07 이후의 과거분)이 같은 작업이다.
기관 누리집에 접속하지 않으므로 GitHub Actions 에서 돈다.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter

from collector.common import config
from collector.sources import gov_benefit, sejong_perform, seoul_culture, seoul_reservation
from collector.sources._fetch import api_fetcher

SOURCES = [seoul_culture, seoul_reservation, sejong_perform, gov_benefit]   # 세종 공연은 문화행사 뒤에: 겹치는 공연을 대조해 뺀다
CACHE_DIR = config.ROOT / "tmp" / "api_cache"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cache", action="store_true")
    args = ap.parse_args()

    config.load_env()
    today = config.today_kst()
    failed = 0

    for module in SOURCES:
        sid = module.SOURCE_ID
        try:
            cache_file = CACHE_DIR / f"{sid}.json"
            if args.cache:
                rows = json.loads(cache_file.read_text(encoding="utf-8"))
            else:
                fetcher = api_fetcher(sid)
                try:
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
                    [i for i in db.select_all("item", "region_id,source_id,title,start_date,end_date,state")
                     if i["state"] in ("active", "changed")])
                print(f"    다른 출처에 이미 있어 뺀 것 {before - len(drafts)}건")
            states = Counter(d["state"] for d in drafts)
            print(f"[{sid}] 받은 행 {len(rows)}건 → 항목 {len(drafts)}건 "
                  f"(진행·예정 {states['active']}, 만료 {states['expired']})")
            if not args.dry_run:
                from collector.pipeline import store
                print("   ", store.save_drafts(sid, drafts))
        except Exception as e:  # 한 출처가 실패해도 나머지는 수집한다
            failed += 1
            print(f"[{sid}] 실패: {type(e).__name__}: {e}")

    if not args.dry_run:
        from collector.pipeline import store
        print(f"만료 처리 {store.expire(today)}건")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
