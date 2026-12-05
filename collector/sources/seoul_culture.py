"""서울시 문화행사 정보 (서울 열린데이터광장 OA-15486, 서비스 culturalEventInfo).

실제 응답으로 확인한 것 (2026-11-30)
- LAT 이 위도, LOT 이 경도다.
- STRTDATE·END_DATE 는 'YYYY-MM-DD 00:00:00.0' 꼴이다.
- HMPG_ADDR 는 서울문화포털의 상세 주소이고 cultcode 가 고유 번호다.
- ORG_NAME 이 '기타'인 행은 시·구·산하기관이 아닌 곳의 행사다.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date

from collector.common import config, regions
from collector.common.http import Fetcher
from collector.sources import _normalize as n
from collector.sources._fetch import seoul_rows

SOURCE_ID = "api-seoul-culture-event"
SERVICE = "culturalEventInfo"

_CULTCODE = re.compile(r"cultcode=(\d+)")
_AGES = {"어린이/청소년 문화행사": "어린이·청소년", "어르신 문화행사": "어르신"}


_HEAD = re.compile(r"^\s*\[([^\]]+)\]")


def category_of(org: str | None, title: str, place: str | None) -> str:
    """기관이 적혀 있으면 공공 행사. '기타'면 민간 행사인데, 이름 앞머리가 '[국립중앙박물관]' 같은 공공 기관이면
    그 기관의 행사로 보고, 장소만 공공 시설이면 '공공 공간의 민간 행사'로 둔다."""
    if org not in (None, "기타"):
        return "public_event"
    head = _HEAD.match(title or "")
    if head and n.PUBLIC_NAME.search(head.group(1)):
        return "public_event"
    return "private_public_space" if n.PUBLIC_NAME.search(place or "") else "private_private_space"


def fetch(fetcher: Fetcher) -> list[dict]:
    return seoul_rows(fetcher, SERVICE)


def normalize(row: dict, *, today: date) -> dict | None:
    """서울 자치구의 행을 항목 초안으로 만든다. 시범 지역은 2025-07 이후의 지난 행사까지, 그 밖은 진행·예정만."""
    region_id = regions.seoul_gu(row.get("GUNAME"))
    if not region_id:
        return None
    start, end = n.parse_date(row.get("STRTDATE")), n.parse_date(row.get("END_DATE"))
    title, link = n.clean(row.get("TITLE")), n.clean(row.get("HMPG_ADDR"))
    if not title or not link or not start or not end or start > end:
        return None
    if end < config.BACKFILL_FROM:
        return None
    if region_id != regions.PILOT and end < today:
        return None                            # 시범 지역 밖은 지난 행사를 거슬러 넣지 않는다

    m = _CULTCODE.search(link)
    external_id = m.group(1) if m else "h-" + hashlib.sha1(
        f"{title}|{start}|{row.get('PLACE')}".encode()).hexdigest()[:16]

    org = n.clean(row.get("ORG_NAME"))
    is_other = org in (None, "기타")
    codename = n.clean(row.get("CODENAME"))
    interests = ["문화"] + (["교육"] if codename == "교육/체험" else [])
    age = _AGES.get((row.get("THEMECODE") or "").strip())

    draft = {
        "region_id": region_id,
        "source_id": SOURCE_ID,
        "external_id": external_id,
        "category": category_of(org, title, n.clean(row.get("PLACE"))),
        "subtype": codename,
        "title": title,
        "start_date": start,
        "end_date": end,
        "time_text": n.clean(row.get("PRO_TIME")),
        "place_text": n.clean(row.get("PLACE")),
        "organizer": None if is_other else org,
        "target_text": n.clean(row.get("USE_TRGT")),
        "cost_text": n.clean(row.get("USE_FEE")) or n.clean(row.get("IS_FREE")),
        "apply_start": None,
        "apply_end": None,
        "apply_method": None,
        "contact": n.org_phone(row.get("INQUIRY")),
        "verify_level": "confirmed",          # 공공 API 로 받은 기관 등록 정보는 공지로 본다
        "poster_status": "link_only" if n.clean(row.get("MAIN_IMG")) else "missing",
        "poster_source": n.clean(row.get("MAIN_IMG")),
        "interests": interests,
        "target_ages": [age] if age else [],
        "_link": link,
        "_place": n.place_draft(region_id, row.get("PLACE"), row.get("LAT"),
                                row.get("LOT"), "seoul_api"),
        "_details": n.detail_lines([("content", row.get("PROGRAM")),
                                    ("cast", row.get("PLAYER")),
                                    ("content", row.get("ETC_DESC"))]),
        "_raw": row,
    }
    return n.finish(draft, today=today)
