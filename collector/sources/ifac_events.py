"""인천문화재단 문화정보 아이큐의 문화행사 (www.ifac.or.kr, 글 번호형).

실사 (2026-12-08, tests/fixtures/ifac-events/)
- robots.txt 가 없다(404). 요청 도구가 허용으로 본다.
- 목록은 한 쪽 12건이고 pageIndex 로 넘긴다. sc_mState=P(진행중)·S(진행예정)로 끝나지 않은 것만 받는다.
- 상세 화면의 정해진 칸: 구분, 기간, 시간, 장소, 주최, 문의, 관람연령, 공연가격, 그리고 장소의 주소.
  인천 밖(서울 등)의 행사도 올라오므로 지역은 주소의 시·군·구로 정한다. 주소가 없으면 넣지 않는다.
- 주최 칸에는 개인 이름이 올 수 있어, 기관으로 보이는 표기만 싣는다.
- 한 번 읽은 상세의 칸 값은 tmp/ifac_cache.json 에 두고, 목록의 기간이 바뀌지 않았으면 다시 열지 않는다
  (첫 실행만 상세를 모두 열고, 다음 날부터는 새 글만 연다).
"""

from __future__ import annotations

import html
import json
import re
from datetime import date

from collector.common import config, regions
from collector.common.http import Fetcher
from collector.sources import _normalize as n

SOURCE_ID = "ifac-events"
BASE = "https://www.ifac.or.kr"
_PATH = "/culturalInfo/cuturalEvents/performanceSrch"
_KEY = "m2501152621396"
MAX_PAGES = 25
CACHE = config.ROOT / "tmp" / "ifac_cache.json"

_TAG = re.compile(r"<[^>]+>")
_ROW = re.compile(r"goView\('(\d+)'\);\">(.*?)</a>", re.S)
_TITLE = re.compile(r'<p class="title">(.*?)</p>', re.S)
_PERIOD = re.compile(r"<b>모임기간</b><span>(.*?)</span>", re.S)
_INFO = re.compile(r'<div class="info">\s*<h6>(.*?)</h6>(.*?)<div class="btnGroup">', re.S)
_FIELD = re.compile(r"<li><b>([^<]+)</b><span>(.*?)</span>\s*</li>", re.S)
_ADDRESS = re.compile(r'<div class="cultureAddress">.*?<b>주소</b><span>(.*?)</span>', re.S)
_IMAGE = re.compile(r"cultureViewVisual\" style=\"background-image: url\('(/common/image\.do\?key=\d+)'\)")
_ORG = re.compile(r"재단|센터|도서관|박물관|미술관|문학관|시어터|극장|회관|공연장|협회|\(사\)|\(주\)|구청|시청|문화원|학교|교육청|인천광역시")


def _text(fragment: str | None) -> str | None:
    text = " ".join(html.unescape(_TAG.sub(" ", fragment or "")).split())
    return text or None


def list_url(state: str, page: int) -> str:
    return f"{BASE}{_PATH}/list.do?key={_KEY}&sc_mState={state}&pageIndex={page}"


def view_url(sn: str) -> str:
    return f"{BASE}{_PATH}/view.do?key={_KEY}&eventSn={sn}"


def list_rows(page: str) -> list[tuple[str, str | None]]:
    """목록 한 쪽에서 (글 번호, 기간 글자)를 뽑는다."""
    return [(sn, _text(p.group(1)) if (p := _PERIOD.search(block)) else None) for sn, block in _ROW.findall(page)]


def detail_fields(page: str) -> dict | None:
    """상세 화면에서 정해진 칸의 값만 뽑는다."""
    info = _INFO.search(page)
    if not info:
        return None
    fields = {(_text(k) or ""): _text(v) for k, v in _FIELD.findall(info.group(2))}
    address, image = _ADDRESS.search(page), _IMAGE.search(page)
    return {"title": _text(info.group(1)), "address": _text(address.group(1)) if address else None,
            "image": image.group(1) if image else None,
            **{k: fields.get(k) for k in ("구분", "기간", "시간", "장소", "주최", "문의", "관람연령", "공연가격")}}


def normalize(sn: str, f: dict, *, today: date) -> dict | None:
    days = (f.get("기간") or "").split("~")
    start, end = n.parse_date(days[0]), n.parse_date(days[-1])
    region_id = regions.of_org(" ".join((f.get("address") or "").split()[:3]))
    if not f.get("title") or not start or not end or start > end or end < today or not region_id or "-" not in region_id:
        return None
    host = f.get("주최")
    draft = {
        "region_id": region_id,
        "source_id": SOURCE_ID,
        "external_id": sn,
        "category": "public_event",
        "subtype": f.get("구분"),
        "title": f["title"],
        "start_date": start,
        "end_date": end,
        "time_text": f.get("시간"),
        "place_text": f.get("장소"),
        "organizer": host if host and _ORG.search(host) else None,
        "target_text": f.get("관람연령"),
        "cost_text": f.get("공연가격"),
        "apply_start": None,
        "apply_end": None,
        "apply_method": None,
        "contact": n.org_phone(f.get("문의")),
        "verify_level": "confirmed",            # 인천문화재단(시 출연 기관)의 문화행사 등록 정보
        "poster_status": "link_only" if f.get("image") else "missing",
        "poster_source": BASE + f["image"] if f.get("image") else None,
        "interests": ["문화"],
        "target_ages": [],
        "_link": view_url(sn),
        "_place": None,                         # 작업 단계에서 장소 사전의 이름과 맞춘다
        "_library": f.get("장소"),
        "_details": [],
        "_raw": {"sn": sn, **{k: v for k, v in f.items() if k not in ("주최", "문의")}},
    }
    return n.finish(draft, today=today)


def _load_cache() -> dict:
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def fetch_drafts(fetcher: Fetcher, *, today: date, limit: int = 0) -> tuple[list[dict], int]:
    """끝나지 않은 글을 목록에서 찾고, 처음 보는 글만 상세를 연다. (초안들, 읽지 못한 글 수)"""
    rows: dict[str, str | None] = {}
    for state in ("P", "S"):
        for page_no in range(1, MAX_PAGES + 1):
            got = list_rows(fetcher.get(list_url(state, page_no), kind="web").text)
            rows.update(got)
            if len(got) < 12 or (limit and len(rows) >= limit):
                break
    cache, drafts, skipped = _load_cache(), [], 0
    try:
        for sn, period in list(rows.items())[: limit or None]:
            hit = cache.get(sn)
            if not hit or hit.get("period") != period:
                fields = detail_fields(fetcher.get(view_url(sn), kind="web").text)
                if not fields:
                    skipped += 1
                    continue
                hit = cache[sn] = {"period": period, "fields": fields}
            d = normalize(sn, hit["fields"], today=today)
            if d:
                drafts.append(d)
            else:
                skipped += 1
    finally:
        CACHE.parent.mkdir(exist_ok=True)
        CACHE.write_text(json.dumps({k: v for k, v in cache.items() if k in rows}, ensure_ascii=False), encoding="utf-8")
    return drafts, skipped
