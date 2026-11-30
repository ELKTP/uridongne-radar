"""종로구 도서관의 좌표를 장소 사전에 넣는다 (서울 열린데이터광장 도서관 현황 2종).

실제 응답으로 확인한 것 (2026-12-01)
- 서비스 SeoulPublicLibraryInfo(공공도서관), SeoulSmallLibraryInfo(작은도서관).
- XCNTS 가 위도, YDNTS 가 경도다. CODE_VALUE 가 자치구 이름이다.

    python -m collector.jobs.load_library_places
"""

from __future__ import annotations

import sys

from collector.common import config, db
from collector.sources import _normalize as n
from collector.sources._fetch import api_fetcher, seoul_rows

SERVICES = ("SeoulPublicLibraryInfo", "SeoulSmallLibraryInfo")
DISTRICT = "종로구"


def main() -> int:
    config.load_env()
    places: dict[str, dict] = {}
    for service in SERVICES:
        fetcher = api_fetcher("api-seoul-culture")
        try:
            rows = seoul_rows(fetcher, service)
        finally:
            fetcher.close()
        for row in rows:
            if (row.get("CODE_VALUE") or "").strip() != DISTRICT:
                continue
            p = n.place_draft(config.REGION_ID, row.get("LBRRY_NAME"), row.get("XCNTS"),
                              row.get("YDNTS"), "public_data")
            if p:
                places[p["id"]] = p
    db.upsert("place", list(places.values()), "id")
    print(f"종로구 도서관 {len(places)}곳을 장소 사전에 넣었다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
