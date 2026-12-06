"""서울시립미술관 교육·행사 (sema.seoul.go.kr/kr/whatson, 글 번호형). 분관마다 구가 다르다.

실사 (2026-12-06, tests/fixtures/junggu-sema/)
- robots.txt 는 /kr/whatson 을 허용한다 (나머지는 대부분 불허).
- 전시는 서울시 문화행사 API 로 이미 들어온다 (10건 중 8건 중복). 그래서 교육 프로그램(EP)과 문화행사(CE)만 받는다.
- 목록은 '오늘부터' 조건으로 한 쪽에 12건, 보통 2쪽이다 (최대 4쪽).
- 상세 화면의 정해진 칸: 교육장소·교육기간·교육시간·교육대상·모집기간·수강료 (행사는 행사장소·행사기간·대상).
  이 칸들은 규칙으로 읽는다. 기간이 '상시'라 날짜가 없는 글, 분관을 알 수 없는 글(찾아가는 교실 등)은 넣지 않는다.
- 신청 화면은 로그인 영역이라 열지 않는다.
"""

from __future__ import annotations

import re
from datetime import date

from collector.common import config
from collector.common.http import Fetcher
from collector.sources import _normalize as n

SOURCE_ID = "junggu-sema"
REGION_ID = "seoul-jung"                        # 본관의 지역. 항목의 지역은 분관에 따라 정한다.
BASE = "https://sema.seoul.go.kr/kr/whatson"
PER_PAGE = 12
MAX_PAGES = 4

# 종류 → (상세 주소, 번호 칸 이름, 장소 칸, 기간 칸, 대상 칸, 세부 유형)
KINDS = {
    "EP": (f"{BASE}/education/detail", "acadmyEeNo", "교육장소", "교육기간", "교육대상", "미술관 교육"),
    "CE": (f"{BASE}/event/detail", "evtNo", "행사장소", "행사기간", "대상", "미술관 행사"),
}
# 장소 칸에 든 분관 이름 → (지역, 장소 사전의 이름). 분관의 소재지는 미술관 '방문하기' 안내에 따른다.
BRANCHES = {
    "서소문본관": ("seoul-jung", "서울시립미술관 서소문본관"),
    "북서울미술관": ("seoul-nowon", "서울시립 북서울미술관"),
    "서서울미술관": ("seoul-geumcheon", "서울시립 서서울미술관"),
    "미술아카이브": ("seoul-jongno", "서울시립 미술아카이브"),
    "사진미술관": ("seoul-dobong", "서울시립 사진미술관"),
    "남서울미술관": ("seoul-gwanak", "서울시립미술관 남서울미술관"),
    "난지미술창작스튜디오": ("seoul-mapo", "난지미술창작스튜디오"),
    "백남준을기억하는집": ("seoul-jongno", "SeMA 백남준기념관"),
}

_ITEM = re.compile(r'<div id="dv_(\d+)"[^>]*data-whatson-menu-div="(\w+)"')
_TITLE = re.compile(r"전시와 프로그램(?:<!--.*?-->)?\s*</a>\s*<br[^>]*>(.*?)</div>", re.S)
_HEAD = re.compile(r'<div class="o_h1[^"]*">\s*([^<]+?)\s*(?:<!--.*?-->)?\s*</div>\s*<p[^>]*>(.*?)</p>', re.S)
_BODY = re.compile(r'<div class="o_textmore wordWrap">(.*?)</div>\s*</div>', re.S)
_COMMENT = re.compile(r"<!--.*?-->", re.S)


def list_url(page: int = 1) -> str:
    return (f"{BASE}/landing?whatsonMenuDivList=EC&whatChoice1=N&whatChoice3=N&whatChoice4=N&whatChoice5=N"
            f"&whenType=FROM_TODAY&currentPage={page}")


def detail_url(kind: str, idx: str) -> str:
    return f"{KINDS[kind][0]}?{KINDS[kind][1]}={idx}"


def list_rows(page: str) -> list[tuple[str, str]]:
    """목록 한 쪽에서 (종류, 글 번호)를 뽑는다. 교육·행사가 아닌 것은 뺀다."""
    return [(kind, idx) for idx, kind in _ITEM.findall(page) if kind in KINDS]


def _text(value: str) -> str | None:
    text = n.clean(_COMMENT.sub("", value).replace("​", ""))
    return " ".join(text.replace("–", "~").split()) if text else None


def _title(page: str) -> str | None:
    """화면 맨 위 '전시와 프로그램' 아래의 제목."""
    m = _TITLE.search(page)
    text = n.clean(m.group(1)) if m else None
    return " ".join(text.split()) if text else None


def branch_of(place_text: str | None) -> tuple[str, str] | None:
    key = "".join((place_text or "").split())
    return next((v for k, v in BRANCHES.items() if k in key), None)


def normalize(page: str, kind: str, idx: str, *, today: date) -> dict | None:
    fields = {}
    for key, value in _HEAD.findall(page):
        text = _text(value)
        if text and key not in fields:
            fields[key] = text
    _, _, place_key, period_key, target_key, subtype = KINDS[kind]
    title = _title(page)
    place_text = fields.get(place_key)
    branch = branch_of(place_text)
    period = [d for d in (n.parse_date(p) for p in (fields.get(period_key) or "").split("~")) if d]
    if not title or not branch or not period or period[0] > period[-1]:
        return None
    if period[-1] < config.BACKFILL_FROM:
        return None

    apply = [d for d in (n.parse_date(p) for p in (fields.get("모집기간") or "").split("~")) if d]
    body = _BODY.search(page)
    body_text = n.clean(_COMMENT.sub("", body.group(1))) if body else None
    hours = fields.get("교육시간")

    draft = {
        "region_id": branch[0],
        "source_id": SOURCE_ID,
        "external_id": f"{kind.lower()}-{idx}",
        "category": "public_event",
        "subtype": subtype,
        "title": title,
        "start_date": period[0],
        "end_date": period[-1],
        "time_text": " ".join(filter(None, [fields.get("교육요일"), hours])) or None,
        "place_text": place_text,
        "organizer": "서울시립미술관",
        "target_text": fields.get(target_key),
        "cost_text": fields.get("수강료"),
        "apply_start": apply[0] if apply else None,
        "apply_end": apply[-1] if apply else None,
        "apply_method": "서울시립미술관 누리집에서 신청" if apply else None,
        "contact": None,
        "verify_level": "confirmed",
        "poster_status": "missing",
        "poster_source": None,
        "interests": ["문화"],
        "target_ages": [],
        "_link": detail_url(kind, idx),
        "_place": None,                         # 작업 단계에서 장소 사전의 이름과 맞춘다
        "_library": branch[1],
        "_details": n.detail_lines([("content", body_text)]),
        "_raw": {"kind": kind, "idx": idx, "title": title, "body": body_text, "fields": fields},
    }
    return n.finish(draft, today=today)


def fetch_drafts(fetcher: Fetcher, *, today: date, limit: int = 0) -> tuple[list[dict], int]:
    """'오늘부터' 목록의 교육·행사 글을 찾아 상세를 받는다. (초안들, 넣지 못한 글 수)"""
    todo: list[tuple[str, str]] = []
    for page_no in range(1, MAX_PAGES + 1):
        text = fetcher.get(list_url(page_no), kind="web").text
        rows = [r for r in list_rows(text) if r not in todo]
        todo += rows
        if len(_ITEM.findall(text)) < PER_PAGE or not rows:     # 마지막 쪽이거나 새 글이 없다
            break
    if limit:
        todo = todo[:limit]
    print(f"[{SOURCE_ID}] 목록에서 찾은 교육·행사 글 {len(todo)}건")
    drafts, skipped = [], 0
    for kind, idx in todo:
        resp = fetcher.get(detail_url(kind, idx), kind="web")
        draft = normalize(resp.text, kind, idx, today=today) if resp.status_code == 200 else None
        if draft:
            drafts.append(draft)
        else:
            skipped += 1
    return drafts, skipped
