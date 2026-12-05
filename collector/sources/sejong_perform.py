"""세종문화회관 공연 정보 (서울 열린데이터광장, 서비스 SJWPerform).

실제 응답으로 확인한 것 (2026-12-03)
- 전체 17,350행이고 과거 공연이 대부분이다. 끝나지 않은 공연은 151건이었다.
- START_DATE·END_DATE 는 'YYYYMMDD' 다. PLACE_LIST 는 공연장 이름('세종체임버홀', '꿈의숲 콘서트홀').
- 세종문화회관이 운영하는 꿈의숲아트센터(강북구)의 공연도 함께 들어 있다.
- PLAY_TIME, SEAT_INFO 는 '{DATE=..., TIME=17:00, ...}, {...}' 꼴의 글자다.
- 서울시 문화행사 정보에도 같은 공연이 들어 있는 경우가 있어, 넣기 전에 이름과 기간으로 대조해 뺀다.

지난 공연은 거슬러 넣지 않는다(진행·예정만).
"""

from __future__ import annotations

import re
from datetime import date

from collector.common.http import Fetcher
from collector.sources import _normalize as n
from collector.sources._fetch import seoul_rows

SOURCE_ID = "api-sejong-perform"
SERVICE = "SJWPerform"
ORG = "세종문화회관"

_TIME = re.compile(r"TIME=(\d{1,2}:\d{2})")
_SEAT = re.compile(r"\{([^{}]*)\}")


def fetch(fetcher: Fetcher) -> list[dict]:
    return seoul_rows(fetcher, SERVICE)


def venue(place: str) -> tuple[str, str] | None:
    """공연장 이름 → (지역 id, 화면에 쓸 장소 표기). 모르는 곳이면 None."""
    place = " ".join(place.split())
    if not place:
        return None
    if place.startswith(("꿈의숲", "상상톡톡")):
        return "seoul-gangbuk", f"꿈의숲아트센터 {place.removeprefix('꿈의숲 ')}"
    if place.startswith("세종") or place == "야외전시":
        return "seoul-jongno", f"{ORG} {place}"
    return None


def _ymd(value) -> date | None:
    text = str(value or "")
    try:
        return date(int(text[:4]), int(text[4:6]), int(text[6:8])) if len(text) == 8 else None
    except ValueError:
        return None


def seats(text: str | None) -> str | None:
    """'{SEAT_PRICE=KRW 70,000, ..., SEAT_RATING=R}, {...}' → 'R KRW 70,000 / S KRW 50,000'."""
    out = []
    for block in _SEAT.findall(text or ""):
        cell = dict(part.split("=", 1) for part in block.split(", ") if "=" in part)
        if cell.get("SEAT_PRICE"):
            out.append(" ".join(x for x in (cell.get("SEAT_RATING"), cell["SEAT_PRICE"]) if x))
    return " / ".join(dict.fromkeys(out)) or None


def normalize(row: dict, *, today: date) -> dict | None:
    start, end = _ymd(row.get("START_DATE")), _ymd(row.get("END_DATE"))
    title, link = n.clean(row.get("TITLE")), n.usable_link(row.get("INFO_URL"))
    external_id = n.clean(row.get("PERFORM_IDX"))
    where = venue(row.get("PLACE_LIST") or "")
    if not title or not link or not external_id or not start or not end or start > end or not where:
        return None
    if end < today:
        return None
    times = sorted(set(_TIME.findall(row.get("PLAY_TIME") or "")))
    age = n.clean(row.get("LIMIT_AGE"))
    draft = {
        "region_id": where[0],
        "source_id": SOURCE_ID,
        "external_id": external_id,
        "category": "public_event",
        "subtype": n.clean(row.get("GENRE_NAME")),
        "title": title,
        "start_date": start,
        "end_date": end,
        "time_text": ", ".join(times) or None,
        "place_text": where[1],
        "organizer": ORG,
        "target_text": f"관람 연령: {age}세 이상" if age and age.isdigit() and int(age) > 0 else None,
        "cost_text": seats(row.get("SEAT_INFO")),
        "apply_start": None,
        "apply_end": None,
        "apply_method": None,
        "contact": n.org_phone(row.get("INQUIRY_PHONE")),
        "verify_level": "confirmed",          # 운영 기관이 공공 API 로 올린 정보는 공지로 본다
        "poster_status": "link_only" if n.clean(row.get("FILE_URL")) else "missing",
        "poster_source": n.clean(row.get("FILE_URL")),
        "interests": ["문화"],
        "target_ages": [],
        "_link": link,
        "_place": None,                        # 좌표는 prepare() 가 장소 사전에서 찾아 붙인다
        "_details": n.detail_lines([("content", row.get("SYNOPSIS")),
                                    ("content", row.get("INTRODUCE_WORK")),
                                    ("cast", row.get("CAST_INTRODUCTION_EDITOR"))]),
        "_raw": row,
    }
    return n.finish(draft, today=today)


def prepare(drafts: list[dict], places: list[dict], items: list[dict]) -> list[dict]:
    """저장하기 전의 손질 (DB 에서 읽은 장소 사전과 기존 항목을 받는다).

    1. 다른 출처에 이미 있는 같은 공연(같은 지역, 이름이 같고 기간이 겹침)은 뺀다.
    2. 장소 사전에 같은 공연장이 있으면 그 좌표를 쓴다. 없으면 같은 건물의 다른 공연장 좌표를 쓴다
       (서울시 API 가 준 좌표다. 새로 만들거나 변환하지 않는다).
    """
    from collector.pipeline import candidates as cd
    from collector.pipeline.extract import squash

    out = []
    for d in drafts:
        same = any(i["region_id"] == d["region_id"] and i["source_id"] != SOURCE_ID
                   and cd.same_name(i["title"], d["title"])
                   and cd.overlaps(str(d["start_date"]), str(d["end_date"]), i["start_date"], i["end_date"])
                   for i in items)
        if same:
            continue
        building = d["place_text"].split(" ")[0]
        local = [p for p in places if p["region_id"] == d["region_id"] and p["name"].startswith(building)]
        hit = next((p for p in local if squash(p["name"]) == squash(d["place_text"])), None) or \
            (sorted(local, key=lambda p: (len(p["name"]), p["name"]))[0] if local else None)
        d["_place"] = {k: hit[k] for k in ("id", "region_id", "name", "lat", "lng", "coord_source")} if hit else None
        out.append(d)
    return out
