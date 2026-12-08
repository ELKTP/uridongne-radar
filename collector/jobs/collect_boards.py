"""기관 게시판 수집. 본인 PC 에서만 돌린다.

    python -m collector.jobs.collect_boards                      모든 게시판의 글을 받아 DB 에 저장
    python -m collector.jobs.collect_boards --dry-run            받기만 하고 저장하지 않음
    python -m collector.jobs.collect_boards --limit 5            게시판마다 상세 글을 5건만 받음 (시험용)
    python -m collector.jobs.collect_boards --only <출처 id>      한 게시판만

게시판: 종로구립도서관(달력 2쪽 + 상세 30~40건), 서대문구립도서관(목록 2~6쪽 + 끝나지 않은 글의 상세 10~30건),
서울도서관(목록 1~3쪽 + 끝나지 않은 글의 상세 5~20건), 서울시립미술관 교육·행사(목록 2~4쪽 + 상세 20~40건),
서대문문화체육회관 공연(목록 1~3쪽 + 끝나지 않은 글의 상세 1~10건).
호스트당 3초 간격이라 게시판 하나에 2~3분 걸린다. 한 곳이 실패해도 다른 곳은 계속한다.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter

from collector.common import config, db
from collector.common.http import Fetcher, HostBlocked, RobotsDisallowed
from collector.sources import (edu_library, gg_foundations, ifac_events, incheon_reserve, jongno_library, sema, seodaemun_culture_hall, seodaemun_library,
                               seoul_library)

# 게시판 모듈의 약속: SOURCE_ID, REGION_ID, fetch_drafts(fetcher, today=, limit=) -> (초안들, 읽지 못한 글 수)
# 항목의 지역은 초안의 region_id 를 따른다 (시립미술관처럼 분관이 여러 구에 있는 곳이 있다).
BOARDS = [jongno_library, seodaemun_library, seoul_library, sema, seodaemun_culture_hall, *edu_library.BOARDS,
          ifac_events, incheon_reserve, *gg_foundations.BOARDS]


def _key(name: str | None) -> str:
    return "".join((name or "").split())


def _place_index(region_id: str) -> dict[str, dict]:
    """장소 사전(공공 API 가 준 좌표)에서 이름이 같은 장소를 찾기 위한 표."""
    return {_key(p["name"]): p for p in db.select_all("place", "*", region_id=region_id)}


def attach_places(drafts: list[dict], places: dict[str, dict]) -> None:
    """좌표를 짐작하지 않는다. 사전에 같은 이름이 있을 때만 지도에 찍는다.

    '아름꿈도서관 2층 프로그램실'처럼 방 이름이 붙은 표기는 도서관 이름으로 맞춘다.
    """
    for d in drafts:
        text, library = _key(d["place_text"]), _key(d["_library"])
        if "온라인" in text or "비대면" in text:      # 온라인 행사는 지도에 찍지 않는다
            continue
        d["_place"] = places.get(text) or places.get(library) or next(
            (p for k, p in places.items() if "도서관" in k + text and len(k) >= 5 and k in text),
            None)


def collect(board, *, dry_run: bool, limit: int) -> None:
    today = config.today_kst()
    fetcher = Fetcher(board.SOURCE_ID)
    try:
        drafts, skipped = board.fetch_drafts(fetcher, today=today, limit=limit)
    finally:
        fetcher.close()
    for d in drafts:
        d["_raw_kind"] = "notice"
    for region_id in sorted({d["region_id"] for d in drafts}):
        attach_places([d for d in drafts if d["region_id"] == region_id], _place_index(region_id))

    states = Counter(d["state"] for d in drafts)
    on_map = sum(1 for d in drafts if d["_place"])
    print(f"[{board.SOURCE_ID}] 항목 {len(drafts)}건 (진행·예정 {states['active']}, 만료 {states['expired']}), "
          f"지도에 찍히는 것 {on_map}건, 넣지 못한 글 {skipped}건 (날짜가 없거나 칸을 읽지 못함)")
    no_place = Counter(d["place_text"] for d in drafts if not d["_place"])
    if no_place:
        print("    장소 사전에 없는 장소:", dict(no_place))
    if not dry_run and drafts:
        from collector.pipeline import store
        print("   ", store.save_drafts(board.SOURCE_ID, drafts))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="")
    args = ap.parse_args()

    config.load_env()
    if config.run_env() != "pc":
        print("기관 누리집 수집은 본인 PC 에서만 돌린다.")
        return 1
    hour = config.now_kst().hour
    if (hour >= 23 or hour < 7) and not args.dry_run:
        print("밤(23시~7시)에는 게시판을 열지 않습니다. 아침에 다시 실행하세요.")
        return 0

    boards = [b for b in BOARDS if not args.only or b.SOURCE_ID == args.only]
    if not boards:
        print("그런 게시판이 없습니다:", args.only, "/ 있는 것:", [b.SOURCE_ID for b in BOARDS])
        return 1
    failed = 0
    for board in boards:
        try:
            collect(board, dry_run=args.dry_run, limit=args.limit)
        except (HostBlocked, RobotsDisallowed, RuntimeError) as e:
            failed += 1
            print(f"[{board.SOURCE_ID}] 받지 못함: {type(e).__name__}: {e}")
    return 1 if failed == len(boards) else 0


if __name__ == "__main__":
    sys.exit(main())
