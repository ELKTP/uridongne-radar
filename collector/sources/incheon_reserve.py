"""인천광역시 온라인통합예약의 강좌/교육·체험·공연/전시 (www.incheon.go.kr/res, 글 번호형).

실사 (2026-12-08, tests/fixtures/incheon-reserve/)
- robots.txt 가 없다(404). 요청 도구가 허용으로 본다. 목록은 로그인 없이 열린다(신청만 로그인).
- 목록 한 쪽 10건, curPage 로 넘긴다. 제목·기관·장소·대상·신청 기간·운영 기간·문의가 목록에 다 있어 상세는 열지 않는다.
- 상세에도 주소가 없다. 지역은 기관 이름이나 장소에 구·군 이름이 적혀 있을 때만 그 구·군으로 하고
  ('강화박물관', '검단소방서', '미추홀구 …'), 없으면 인천(광역)으로 둔다. 짐작으로 구를 붙이지 않는다.
- 공연/전시 목록은 먼 날짜가 앞에 오고 끝난 것이 뒤에 온다. 끝나지 않은 줄이 없는 쪽에서 멈춘다.
"""

from __future__ import annotations

import html
import re
from datetime import date

from collector.common import regions
from collector.common.http import Fetcher
from collector.sources import _normalize as n

SOURCE_ID = "incheon-reserve"
BASE = "https://www.incheon.go.kr"
MAX_PAGES = 10
# 메뉴 → (종류 이름, 관심사)
MENUS = {"RE010101": ("강좌·교육", ["교육"]), "RE030101": ("체험", ["문화"]), "RE050101": ("공연·전시", ["문화"])}

_TAG = re.compile(r"<[^>]+>")
_ITEM = re.compile(r'<a href="(/res/RE\d+/\w+View\?[^"]*?resveProgrmSeCode=(\w)&amp;progrmSn=(\d+)[^"]*)">(.*?)</a>\s*</li>', re.S)
_NAME = re.compile(r'<strong class="reservation-name">(.*?)(?:<i |</strong>)', re.S)
_PAIR = re.compile(r"<dt>([^<]*)</dt>\s*<dd>(.*?)</dd>\s*</dl>", re.S)
_GROUP = re.compile(r'<div class="item-data-group">(.*?)</div>', re.S)
_SPAN = re.compile(r'<span class="item">([^<]*)</span>\s*<span>(.*?)</span>', re.S)
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_CLOCK = re.compile(r"(\d{1,2}:\d{2})\s*~\s*(\d{1,2}:\d{2})")
# 구·군 이름의 앞부분 뒤에 시설 낱말이 바로 붙은 기관 이름만 그 구·군으로 본다 ('연수', '강화' 같은 보통 낱말과 헷갈리지 않게).
_FACILITY = r"(?:박물관|소방서|공원사업소|도서관|구청|군청|보건소|문화회관|선사박물관)"


def _text(fragment: str | None) -> str | None:
    text = " ".join(html.unescape(_TAG.sub(" ", fragment or "")).split())
    return text or None


def region_of(agency: str | None, place: str | None) -> str:
    both = f"{agency or ''} {place or ''}"
    for name, rid in regions.INCHEON.items():
        if name in both or re.search(re.escape(name[:-1]) + _FACILITY, agency or ""):
            return f"incheon-{rid}"
    return "incheon"


def parse(page: str, menu: str, *, today: date) -> tuple[list[dict], int, int]:
    """목록 한 쪽 → (초안들, 줄 수, 읽지 못한 줄 수)."""
    drafts, bad = [], 0
    items = _ITEM.findall(page)
    for href, code, sn, block in items:
        name = _NAME.search(block)
        pairs = dict(_PAIR.findall(block))
        spans = {(_text(k) or ""): v for k, v in _SPAN.findall(pairs.get("일자", ""))}
        period = next((spans[k] for k in ("수강", "운영", "공연/전시") if k in spans), "")
        days, applies = _DATE.findall(period), _DATE.findall(spans.get("신청", ""))
        title = _text(name.group(1)) if name else None
        if not title or not days:
            bad += 1
            continue
        start, end = n.parse_date(days[0]), n.parse_date(days[-1])
        if not start or not end or start > end or end < today:
            continue
        agency = _text(pairs.get("기관") or pairs.get("운영기관"))
        groups = _GROUP.findall(pairs.get("장소", ""))
        place = _text(groups[0] if groups else pairs.get("장소"))
        if not place or place.startswith("회관공연"):          # 공연장 이름 대신 분류만 적힌 줄
            place = agency
        clock = _CLOCK.search(_text(pairs.get("장소")) or "") or _CLOCK.search(period)
        draft = {
            "region_id": region_of(agency, place),
            "source_id": SOURCE_ID,
            "external_id": f"{code}-{sn}",
            "category": "public_event",
            "subtype": MENUS[menu][0],
            "title": title,
            "start_date": start,
            "end_date": end,
            "time_text": f"{clock.group(1)}~{clock.group(2)}" if clock else _text(spans.get("시간")),
            "place_text": place,
            "organizer": agency,
            "target_text": _text(pairs.get("대상")),
            "cost_text": "무료" if 'class="accept free"' in block else None,
            "apply_start": n.parse_date(applies[0]) if applies else None,
            "apply_end": n.parse_date(applies[-1]) if applies else None,
            "apply_method": "인천광역시 온라인통합예약에서 신청" if applies else None,
            "contact": n.org_phone(_text(pairs.get("문의") or pairs.get("문의처"))),
            "verify_level": "confirmed",
            "poster_status": "missing",
            "poster_source": None,
            "interests": MENUS[menu][1],
            "target_ages": [],
            "_link": BASE + html.unescape(href),
            "_place": None,                         # 작업 단계에서 장소 사전의 이름과 맞춘다
            "_library": agency,
            "_details": [],
            "_raw": {"id": f"{code}-{sn}", "title": title, "agency": agency, "place": place,
                     "period": _text(period), "apply": _text(spans.get("신청"))},
        }
        drafts.append(n.finish(draft, today=today))
    return drafts, len(items), bad


def list_url(menu: str, page: int) -> str:
    return f"{BASE}/res/{menu}?curPage={page}"


def fetch_drafts(fetcher: Fetcher, *, today: date, limit: int = 0) -> tuple[list[dict], int]:
    found: dict[str, dict] = {}
    skipped = 0
    for menu in MENUS:
        for page_no in range(1, MAX_PAGES + 1):
            drafts, rows, bad = parse(fetcher.get(list_url(menu, page_no), kind="web").text, menu, today=today)
            skipped += bad
            found.update((d["external_id"], d) for d in drafts)
            if rows < 10 or not drafts or (limit and len(found) >= limit):
                break
    out = list(found.values())
    _use_place_dictionary(out)
    return (out[:limit] if limit else out), skipped


def _use_place_dictionary(drafts: list[dict]) -> None:
    """구·군을 정하지 못한 줄은, 기관 이름이 장소 사전의 이름과 똑같을 때만 그 장소의 구·군으로 옮긴다."""
    from collector.common import db

    key = lambda s: "".join((s or "").split())
    known = {key(p["name"]): p["region_id"] for p in db.select_all("place", "name,region_id")
             if p["region_id"].startswith("incheon-")}
    for d in drafts:
        if d["region_id"] == "incheon" and key(d["organizer"]) in known:
            d["region_id"] = known[key(d["organizer"])]
