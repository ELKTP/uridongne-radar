"""서울시 공공서비스예약 종합 (서울 열린데이터광장 OA-20497, 서비스 tvYeyakCOllect).

실제 응답으로 확인한 것 (2026-11-30)
- X 가 경도, Y 가 위도다.
- DIV 는 문화행사·교육·체육시설·시설대관 등이다. 체육시설 이용과 시설 대관은
  '행사'(기간이 정해져 있고 누구나 참여할 수 있으며 장소가 특정된 것)가 아니므로 넣지 않는다.
"""

from __future__ import annotations

import re
from datetime import date

from collector.common import config, regions
from collector.common.http import Fetcher
from collector.sources import _normalize as n
from collector.sources._fetch import seoul_rows

SOURCE_ID = "api-seoul-reservation"
SERVICE = "tvYeyakCOllect"
EVENT_DIVS = {"문화행사": "문화", "교육": "교육"}
# 소분류로 관심 분야를 더 가늘게 나눈다. 큰 분류만 쓰면 키즈카페·숲 체험까지 모두 '문화'가 된다
# (2026-12-05 베타테스트: 거의 모든 항목에 '관심 분야(문화)'가 붙어 구분이 되지 않음).
SUBTYPE_INTERESTS = {
    "서울형키즈카페": ["육아"],
    "산림여가": ["건강"],
    "스포츠": ["건강"],
    "청년정보": ["청년"],
    "교육체험": ["교육"],
}


def interests_of(div: str, subtype: str | None) -> list[str]:
    return SUBTYPE_INTERESTS.get((subtype or "").strip(), [EVENT_DIVS[div]])


# 모든 예약 글의 앞에 똑같이 붙는 이용 약관·회원 안내 문단. 행사 소개가 아니므로 상세 내용에서 뺀다.
BOILERPLATE = ("공공시설 예약서비스 이용시 필수 준수사항", "서울시 통합 회원에 가입")
# 글의 틀: '1. …준수사항  2. 시설예약  3. 상세내용  4. 주의사항'. 소개는 3번 뒤에 온다.
_DETAIL_START = re.compile(r"3\.\s*상세\s*내용")
_HEADING = re.compile(r"^\d+\.\s*(상세\s*내용|주의\s*사항|시설\s*예약)$")


def _junk(line: str) -> bool:
    """내용 없이 제목만 남은 줄('4. 주의사항')이나 약관 줄인가."""
    line = line.replace("↵", "").strip()
    return not line or bool(_HEADING.match(line)) or any(b in line for b in BOILERPLATE)


def _without_boilerplate(text) -> str | None:
    """소개 글만 남긴다. 소개가 그림으로만 올라온 글은 남는 것이 없어 None 이 된다."""
    text = n.clean(text) or ""
    starts = list(_DETAIL_START.finditer(text))
    if starts:
        text = text[starts[-1].end():]
    lines = [ln.replace("↵", "").strip() for ln in text.split("\n") if not _junk(ln)]
    return "\n".join(lines) or None


def fetch(fetcher: Fetcher) -> list[dict]:
    return seoul_rows(fetcher, SERVICE)


def normalize(row: dict, *, today: date) -> dict | None:
    region_id = regions.seoul_gu(row.get("AREANM"))
    if not region_id:
        return None
    div = (row.get("DIV") or "").strip()
    if div not in EVENT_DIVS:
        return None
    title, link = n.clean(row.get("SVCNM")), n.clean(row.get("SVCURL"))
    external_id = n.clean(row.get("SVCID"))
    start, end = n.parse_date(row.get("SVCOPNBGNDT")), n.parse_date(row.get("SVCOPNENDDT"))
    if not title or not link or not external_id or not start or not end or start > end:
        return None
    if end < config.BACKFILL_FROM:
        return None
    if region_id != regions.PILOT and end < today:
        return None                            # 시범 지역 밖은 지난 행사를 거슬러 넣지 않는다

    subtype = n.clean(row.get("MINCLASSNM")) or n.clean(row.get("MAXCLASSNM"))
    draft = {
        "region_id": region_id,
        "source_id": SOURCE_ID,
        "external_id": external_id,
        "category": "public_event",
        "subtype": subtype,
        "title": title,
        "start_date": start,
        "end_date": end,
        "time_text": n.clock_text(row.get("V_MIN"), row.get("V_MAX")),
        "place_text": n.real_place(row.get("PLACENM")),
        "organizer": None,                    # 응답에 주최 기관 필드가 없다
        "target_text": n.clean(row.get("USETGTINFO")),
        "cost_text": n.clean(row.get("PAYATNM")),
        "apply_start": n.parse_date(row.get("RCPTBGNDT")),
        "apply_end": n.parse_date(row.get("RCPTENDDT")),
        "apply_method": "서울시 공공서비스예약 누리집에서 예약",
        "contact": n.org_phone(row.get("TELNO")),
        "verify_level": "confirmed",
        "poster_status": "link_only" if n.clean(row.get("IMGURL")) else "missing",
        "poster_source": n.clean(row.get("IMGURL")),
        "interests": interests_of(div, subtype),
        "target_ages": [],
        "_link": link,
        "_place": n.place_draft(region_id, row.get("PLACENM"), row.get("Y"),
                                row.get("X"), "seoul_api"),
        "_details": n.detail_lines([("content", _without_boilerplate(row.get("DTLCONT")))]),
        "_raw": row,
    }
    return n.finish(draft, today=today)
