"""서울도서관 강좌·행사 신청 목록 (lib.seoul.go.kr/lecture, 글 번호형). 중구 서울광장 옆.

실사 (2026-12-06, tests/fixtures/junggu-seoul-library/)
- robots.txt 는 /search/, /apload/ 등을 막는다. /lecture/ 목록과 상세는 허용이다.
  포스터 그림은 막힌 /apload/ 아래에 있어 받지도 싣지도 않는다.
- 목록은 새 글이 앞에 오고 한 쪽에 20건(cpp=20)이다. 뒤쪽은 끝난 강좌라, 끝나지 않은 글이 있는 쪽까지만 넘긴다 (최대 3쪽).
- 상세 화면의 정해진 칸: 대상, 장소, 교육기간, 요일/시간, 접수기간, 이용료, 문의전화, 모집방법.
  이 칸들은 규칙으로 읽는다. 신청 화면(/lecture/agree/)은 로그인 영역이라 열지 않는다.
"""

from __future__ import annotations

import html
import re
from datetime import date

from collector.common import config
from collector.common.http import Fetcher
from collector.sources import _normalize as n

SOURCE_ID = "junggu-seoul-library"
REGION_ID = "seoul-jung"
BASE = "https://lib.seoul.go.kr/lecture"
PER_PAGE = 20
MAX_PAGES = 3

_ITEM = re.compile(r'<p class="lectureTit">\s*<a href="/lecture/applyDetail/(\d+)"(.*?)</dl>', re.S)
_PAIR = re.compile(r"<dt>([^<]+)</dt>\s*<dd>(.*?)(?=</dd>|<dt>|</dl>)", re.S)
_HEAD = re.compile(r'<div class="detail">\s*<p class="lectureTit">(.*?)</p>\s*<dl>(.*?)</dl>', re.S)
_BODY = re.compile(r'<div class="boardContent">(.*?)</div>\s*(?:<div class="buttons">|<!--|</div>)', re.S)
_SLASH_DATE = re.compile(r"(20\d{2})/(\d{1,2})/(\d{1,2})")


def list_url(page: int = 1) -> str:
    return f"{BASE}/applyList?pn={page}&cpp={PER_PAGE}"


def detail_url(idx: str) -> str:
    return f"{BASE}/applyDetail/{idx}"


def _dates(text: str | None) -> list[date]:
    """'2026/12/03 17:00 ~ 2026/12/09 16:00' 에서 날짜들을 차례로 읽는다."""
    found = []
    for y, m, d in _SLASH_DATE.findall(text or ""):
        try:
            found.append(date(int(y), int(m), int(d)))
        except ValueError:
            continue
    return found


def _fields(block: str) -> dict[str, str]:
    out = {}
    for key, value in _PAIR.findall(block):
        text = n.clean(value.replace("​", ""))
        if text:
            out[key.strip()] = " ".join(text.split())
    return out


def list_rows(page: str) -> list[tuple[str, date | None]]:
    """목록 한 쪽에서 (글 번호, 끝나는 날)을 뽑는다."""
    rows = []
    for idx, block in _ITEM.findall(page):
        days = _dates(_fields(block).get("교육기간"))
        rows.append((idx, days[-1] if days else None))
    return rows


def normalize(page: str, idx: str, *, today: date) -> dict | None:
    head = _HEAD.search(page)
    if not head:
        return None
    title = " ".join(html.unescape(re.sub(r"<[^>]+>", "", head.group(1))).split())
    fields = _fields(head.group(2))

    period, apply = _dates(fields.get("교육기간")), _dates(fields.get("접수기간"))
    if not title or not period or period[0] > period[-1]:
        return None
    if period[-1] < config.BACKFILL_FROM:
        return None

    body = _BODY.search(page)
    body_text = n.clean(body.group(1).replace("​", "")) if body else None
    how = fields.get("모집방법")

    draft = {
        "region_id": REGION_ID,
        "source_id": SOURCE_ID,
        "external_id": f"lecture-{idx}",
        "category": "public_event",
        "subtype": "도서관 프로그램",
        "title": title,
        "start_date": period[0],
        "end_date": period[-1],
        "time_text": fields.get("요일/시간"),
        "place_text": fields.get("장소"),
        "organizer": "서울도서관",
        "target_text": fields.get("대상"),
        "cost_text": fields.get("이용료"),
        "apply_start": apply[0] if apply else None,
        "apply_end": apply[-1] if apply else None,
        "apply_method": f"서울도서관 누리집에서 {how}" if how and "온라인" in how else how,
        "contact": n.org_phone(fields.get("문의전화")),
        "verify_level": "confirmed",
        "poster_status": "missing",             # 그림이 robots.txt 가 막은 경로에 있다
        "poster_source": None,
        "interests": ["독서"],
        "target_ages": [],
        "_link": detail_url(idx),
        "_place": None,                         # 작업 단계에서 장소 사전의 이름과 맞춘다
        "_library": "서울도서관",
        "_details": n.detail_lines([("content", body_text)]),
        "_raw": {"idx": idx, "title": title, "body": body_text, "fields": fields},
    }
    return n.finish(draft, today=today)


def fetch_drafts(fetcher: Fetcher, *, today: date, limit: int = 0) -> tuple[list[dict], int]:
    """목록에서 끝나지 않은 글을 찾아 상세를 받는다. (초안들, 읽지 못한 글 수)"""
    todo: list[str] = []
    for page_no in range(1, MAX_PAGES + 1):
        rows = list_rows(fetcher.get(list_url(page_no), kind="web").text)
        alive = [idx for idx, end in rows if end is None or end >= today]
        todo += alive
        if len(rows) < PER_PAGE or not alive:   # 마지막 쪽이거나, 이 쪽의 글이 모두 끝났다
            break
    if limit:
        todo = todo[:limit]
    print(f"[{SOURCE_ID}] 목록에서 찾은 끝나지 않은 글 {len(todo)}건")
    drafts, skipped = [], 0
    for idx in todo:
        resp = fetcher.get(detail_url(idx), kind="web")
        draft = normalize(resp.text, idx, today=today) if resp.status_code == 200 else None
        if draft:
            drafts.append(draft)
        else:
            skipped += 1
    return drafts, skipped
