"""기관 게시판 수집 (2구간: 종로구립도서관 1곳). 본인 PC 에서만 돌린다.

    python -m collector.jobs.collect_boards            이번 달·다음 달 글을 받아 DB 에 저장
    python -m collector.jobs.collect_boards --dry-run  받기만 하고 저장하지 않음
    python -m collector.jobs.collect_boards --limit 5  상세 글을 5건만 받음 (시험용)

요청 수: 달력 2쪽 + 상세 글(달마다 30~40건). 호스트당 3초 간격이라 3~5분 걸린다.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import date

from collector.common import config, db
from collector.common.http import Fetcher
from collector.sources import jongno_library as lib


def _key(name: str | None) -> str:
    return "".join((name or "").split())


def _place_index() -> dict[str, dict]:
    """장소 사전(공공 API 가 준 좌표)에서 이름이 같은 장소를 찾기 위한 표."""
    return {_key(p["name"]): p for p in db.select_all("place", "*", region_id=config.REGION_ID)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    config.load_env()
    if config.run_env() != "pc":
        print("기관 누리집 수집은 본인 PC 에서만 돌린다.")
        return 1
    hour = config.now_kst().hour
    if (hour >= 23 or hour < 7) and not args.dry_run:
        print("밤(23시~7시)에는 게시판을 열지 않습니다. 아침에 다시 실행하세요.")
        return 0
    today = config.today_kst()
    next_month = date(today.year + (today.month == 12), today.month % 12 + 1, 1)

    fetcher = Fetcher(lib.SOURCE_ID)
    drafts, skipped = [], 0
    try:
        ids: set[str] = set()
        for month in (today, next_month):
            ids |= set(lib.list_ids(fetcher.get(lib.month_url(month), kind="web").text))
        todo = sorted(ids, key=int)
        if args.limit:
            todo = todo[-args.limit:]
        print(f"[{lib.SOURCE_ID}] 달력에서 찾은 글 {len(ids)}건, 받을 글 {len(todo)}건")
        for wr_id in todo:
            resp = fetcher.get(lib.detail_url(wr_id), kind="web")
            draft = lib.normalize(resp.text, wr_id, today=today) if resp.status_code == 200 else None
            if draft:
                draft["_raw_kind"] = "notice"
                drafts.append(draft)
            else:
                skipped += 1
    finally:
        fetcher.close()

    places = _place_index()
    for d in drafts:
        # 좌표를 짐작하지 않는다. 사전에 같은 이름이 있을 때만 지도에 찍는다.
        # '아름꿈도서관 2층 프로그램실'처럼 방 이름이 붙은 표기는 도서관 이름으로 맞춘다.
        text, library = _key(d["place_text"]), _key(d["_library"])
        if "온라인" in text:                    # 온라인 행사는 지도에 찍지 않는다
            continue
        d["_place"] = places.get(text) or places.get(library) or next(
            (p for k, p in places.items() if "도서관" in k + text and len(k) >= 5 and k in text),
            None)

    states = Counter(d["state"] for d in drafts)
    on_map = sum(1 for d in drafts if d["_place"])
    print(f"[{lib.SOURCE_ID}] 항목 {len(drafts)}건 (진행·예정 {states['active']}, 만료 {states['expired']}), "
          f"지도에 찍히는 것 {on_map}건, 읽지 못한 글 {skipped}건")
    no_place = Counter(d["place_text"] for d in drafts if not d["_place"])
    if no_place:
        print("    장소 사전에 없는 장소:", dict(no_place))
    if not args.dry_run and drafts:
        from collector.pipeline import store
        print("   ", store.save_drafts(lib.SOURCE_ID, drafts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
