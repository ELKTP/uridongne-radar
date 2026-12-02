"""서울시 공공서비스예약 종합 (서울 열린데이터광장 OA-20497, 서비스 tvYeyakCOllect).

실제 응답으로 확인한 것 (2026-11-30)
- X 가 경도, Y 가 위도다.
- DIV 는 문화행사·교육·체육시설·시설대관 등이다. 체육시설 이용과 시설 대관은
  '행사'(기간이 정해져 있고 누구나 참여할 수 있으며 장소가 특정된 것)가 아니므로 넣지 않는다.
"""

from __future__ import annotations

from datetime import date

from collector.common import config, regions
from collector.common.http import Fetcher
from collector.sources import _normalize as n
from collector.sources._fetch import seoul_rows

SOURCE_ID = "api-seoul-reservation"
SERVICE = "tvYeyakCOllect"
EVENT_DIVS = {"문화행사": "문화", "교육": "교육"}


# 모든 예약 글의 앞에 똑같이 붙는 이용 약관 문단. 행사 소개가 아니므로 상세 내용에서 뺀다.
BOILERPLATE = "공공시설 예약서비스 이용시 필수 준수사항"


def _without_boilerplate(text) -> str | None:
    lines = [ln for ln in (n.clean(text) or "").split("\n") if BOILERPLATE not in ln]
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

    v_min, v_max = n.clean(row.get("V_MIN")), n.clean(row.get("V_MAX"))
    draft = {
        "region_id": region_id,
        "source_id": SOURCE_ID,
        "external_id": external_id,
        "category": "public_event",
        "subtype": n.clean(row.get("MINCLASSNM")) or n.clean(row.get("MAXCLASSNM")),
        "title": title,
        "start_date": start,
        "end_date": end,
        "time_text": f"{v_min}~{v_max}" if v_min and v_max else None,
        "place_text": n.clean(row.get("PLACENM")),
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
        "interests": [EVENT_DIVS[div]],
        "target_ages": [],
        "_link": link,
        "_place": n.place_draft(region_id, row.get("PLACENM"), row.get("Y"),
                                row.get("X"), "seoul_api"),
        "_details": n.detail_lines([("content", _without_boilerplate(row.get("DTLCONT")))]),
        "_raw": row,
    }
    return n.finish(draft, today=today)
