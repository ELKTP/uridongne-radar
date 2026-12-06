"""서대문구립도서관 도서관행사·문화강좌 (lib.sdm.or.kr, 글 번호형).

실사 (2026-12-06, tests/fixtures/seodaemun-library/)
- robots.txt 는 자료 검색 결과 화면만 막는다. 행사·강좌 목록과 상세는 허용이다.
- 목록은 새 글이 앞에 오고 한 쪽에 10건이다. 뒤쪽은 거의 끝난 행사라, 끝나지 않은 글이 있는 쪽까지만 넘긴다 (최대 5쪽).
- 상세 화면의 정해진 칸: 대상, 장소/강좌유형, 모집기간, 행사기간(강좌기간), 행사시간(강의시간), 수강료, 재료비, 문의.
  이 칸들은 규칙으로 읽는다. 담당자·강사 이름 칸은 읽지 않는다 (개인 이름은 싣지 않는다).
"""

from __future__ import annotations

import html
import re
from datetime import date

from collector.common import config
from collector.common.http import Fetcher
from collector.sources import _normalize as n

SOURCE_ID = "seodaemun-library"
REGION_ID = "seoul-seodaemun"
BASE = "https://lib.sdm.or.kr/sdmlib/menu"
MAX_PAGES = 5

# kind → (목록 주소, 상세 주소, 번호 칸 이름, 기간 칸 이름, 시간 칸 이름)
KINDS = {
    "event": (f"{BASE}/10091/program/30025/eventList.do", f"{BASE}/10091/program/30025/eventDetail.do",
              "eventIdx", "행사기간", "행사시간"),
    "lecture": (f"{BASE}/10088/program/30024/lectureList.do", f"{BASE}/10088/program/30024/lectureDetail.do",
                "lectureIdx", "강좌기간", "강의시간"),
}

_ARTICLE = re.compile(r'<div class="article-list">(.*?)(?=<div class="article-list">|<div class="pagingWrap">)', re.S)
_IDX = re.compile(r"fnDetail\('(\d+)'\)")
_TITLE = re.compile(r'<div class="article-viewTit">(.*?)</div>', re.S)
_LIB = re.compile(r'<span class="lib[^"]*">([^<]*)</span>')
_FIELD = re.compile(r"<li[^>]*>\s*<strong>([^<]+)</strong>(.*?)</li>", re.S)
_BODY = re.compile(r'<div class="content">(.*?)</div>\s*</div>\s*</div>\s*<!-- //', re.S)
_IMG = re.compile(r'<img[^>]+src="(/attachfile/[^"]+)"')
_ONLINE = re.compile(r"접수:\s*\d+\s*/\s*(\d+)")
_ZERO = re.compile(r"^0\s*원")
# 목록의 도서관 꼬리표 → 장소 사전에 있는 이름. 장소 칸이 빈 글에서만 쓴다.
_LIB_NAMES = {"이진아": "서대문구립이진아기념도서관", "새롬": "남가좌 새롬어린이도서관", "도담": "홍은도담도서관",
              "해담는": "해담는도서관"}


def list_url(kind: str, page: int = 1) -> str:
    return f"{KINDS[kind][0]}?currentPageNo={page}"


def detail_url(kind: str, idx: str) -> str:
    return f"{KINDS[kind][1]}?{KINDS[kind][2]}={idx}"


def list_rows(page: str, kind: str) -> list[tuple[str, date | None]]:
    """목록 한 쪽에서 (글 번호, 끝나는 날)을 뽑는다."""
    label = KINDS[kind][3]
    rows = []
    for block in _ARTICLE.findall(page):
        m = _IDX.search(block)
        if not m:
            continue
        period = re.search(label + r"\s*:(.*?)</span>", block, re.S)
        rows.append((m.group(1), n.last_date(n.clean(period.group(1))) if period else None))
    return rows


def _cost(fee: str | None, material: str | None) -> str | None:
    """수강료 칸의 값을 그대로 쓴다. '0원 / 1주'는 무료로 읽는다. 재료비가 있으면 덧붙인다."""
    if not fee:
        return None
    text = "무료" if _ZERO.match(fee) else fee
    if material and not _ZERO.match(material):
        text += f" (재료비 {material})"
    return text


def normalize(page: str, kind: str, idx: str, *, today: date) -> dict | None:
    head = _TITLE.search(page)
    if not head:
        return None
    lib = _LIB.search(head.group(1))
    library = n.clean(lib.group(1)) if lib else None
    # 제목에 <강좌 이름> 같은 꺾쇠가 들어 있어 꼬리표 제거를 거치지 않고 읽는다.
    title = " ".join(html.unescape(_LIB.sub("", head.group(1))).split())
    fields = {n.clean(k): n.clean(v) for k, v in _FIELD.findall(page)}

    period = (fields.get(KINDS[kind][3]) or "").split("~")
    apply = (fields.get("모집기간") or "").split("~")
    start, end = n.parse_date(period[0]), n.parse_date(period[-1])
    if not title or not start or not end or start > end:
        return None
    if end < config.BACKFILL_FROM:
        return None

    # '홍은도담도서관 2층 종합자료실 / 3층 다목적실 /\n대면' → 장소와 진행 방식
    where = [p.strip(" /") for p in (fields.get("장소/강좌유형") or "").split("\n") if p.strip(" /")]
    mode = where.pop() if where and where[-1] in ("대면", "비대면", "온라인", "혼합") else None
    place_text = " ".join(where) or _LIB_NAMES.get(library or "")
    if mode and mode != "대면":
        place_text = f"{place_text} ({mode})" if place_text else mode

    hours = fields.get(KINDS[kind][4])
    online = _ONLINE.search(fields.get("온라인 접수현황") or "")
    body = _BODY.search(page)
    body_text = n.clean(body.group(1)) if body else None
    image = _IMG.search(body.group(1)) if body else None

    draft = {
        "region_id": REGION_ID,
        "source_id": SOURCE_ID,
        "external_id": f"{kind}-{idx}",
        "category": "public_event",
        "subtype": "도서관 프로그램",
        "title": title,
        "start_date": start,
        "end_date": end,
        "time_text": " ".join(hours.split()) if hours else None,
        "place_text": place_text,
        "organizer": "서대문구립도서관",
        "target_text": fields.get("대상"),
        "cost_text": _cost(fields.get("수강료"), fields.get("재료비")),
        "apply_start": n.parse_date(apply[0]),
        "apply_end": n.parse_date(apply[-1]),
        "apply_method": "서대문구립도서관 누리집에서 접수" if online and int(online.group(1)) > 0 else None,
        "contact": n.org_phone(fields.get("문의")),
        "verify_level": "confirmed",
        "poster_status": "link_only" if image else "missing",
        "poster_source": "https://lib.sdm.or.kr" + image.group(1) if image else None,
        "interests": ["독서"],
        "target_ages": [],
        "_link": detail_url(kind, idx),
        "_place": None,                         # 작업 단계에서 장소 사전의 이름과 맞춘다
        "_library": library,
        "_details": n.detail_lines([("content", body_text)]),
        "_raw": {"kind": kind, "idx": idx, "title": title, "library": library, "body": body_text,
                 "fields": {k: v for k, v in fields.items() if k not in ("담당자", "강사명")}},
    }
    return n.finish(draft, today=today)


def fetch_drafts(fetcher: Fetcher, *, today: date, limit: int = 0) -> tuple[list[dict], int]:
    """목록에서 끝나지 않은 글을 찾아 상세를 받는다. (초안들, 읽지 못한 글 수)"""
    todo: list[tuple[str, str]] = []
    for kind in KINDS:
        for page_no in range(1, MAX_PAGES + 1):
            rows = list_rows(fetcher.get(list_url(kind, page_no), kind="web").text, kind)
            alive = [(kind, idx) for idx, end in rows if end is None or end >= today]
            todo += alive
            if len(rows) < 10 or not alive:     # 마지막 쪽이거나, 이 쪽의 글이 모두 끝났다
                break
    if limit:
        todo = todo[:limit]
    print(f"[{SOURCE_ID}] 목록에서 찾은 끝나지 않은 글 {len(todo)}건")
    drafts, skipped = [], 0
    for kind, idx in todo:
        resp = fetcher.get(detail_url(kind, idx), kind="web")
        draft = normalize(resp.text, kind, idx, today=today) if resp.status_code == 200 else None
        if draft:
            drafts.append(draft)
        else:
            skipped += 1
    return drafts, skipped
