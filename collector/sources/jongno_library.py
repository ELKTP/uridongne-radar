"""종로구립도서관 독서·문화 프로그램 게시판 (lib.jongno.go.kr, 글 번호형).

실사 (2026-12-01, tests/fixtures/jongno-library/SURVEY.md)
- robots.txt 는 전부 허용이다.
- 달력 화면(?month=YYYY-MM)에 그 달에 열리는 글이 모두 나온다. 글 주소는 wr_id 로 고유하다.
- 신청기간·강좌장소·강좌기간·강좌시간·정원은 정해진 칸에 있어 규칙으로 읽는다.
  대상·참가비는 본문에만 있으므로 여기서는 채우지 않는다 (확인되지 않음으로 남는다).
"""

from __future__ import annotations

import html
import re
from datetime import date

from collector.common import config
from collector.common.http import Fetcher
from collector.sources import _normalize as n

SOURCE_ID = "jongno-library"
REGION_ID = config.REGION_ID
BOARD = "https://lib.jongno.go.kr/bbs/board.php?bo_table=ReadingPgm"

# 달을 지정하면 주소가 ...&month=2026-12&wr_id=6241 꼴로 바뀐다.
_ID = re.compile(r"bo_table=ReadingPgm(?:&(?:amp;)?month=[\d-]+)?&(?:amp;)?wr_id=(\d+)")
_SUBJECT = re.compile(r'class="culturelecture_subject">(.*?)</h3>', re.S)
_FIELD = re.compile(r"<h3>\s*<strong>([^<]+)</strong>\s*:(.*?)</h3>", re.S)
_BODY = re.compile(r'<div id="bo_v_con">(.*?)<!--\s*}\s*본문 내용 끝', re.S)
_THUMB = re.compile(r"<div class=\"thumbnail\">\s*<img src='([^']+)'")
_TAIL = re.compile(r"\s*\(\s*([^()]+?)\s*\)\s*$")
_PHONE = re.compile(r"0\d{1,2}-\d{3,4}-\d{4}")


def month_url(month: date) -> str:
    return f"{BOARD}&month={month:%Y-%m}"


def detail_url(wr_id: str) -> str:
    return f"{BOARD}&wr_id={wr_id}"


def list_ids(page: str) -> list[str]:
    """달력 화면에서 글 번호를 뽑는다. 같은 글이 여러 날에 걸쳐 나오므로 한 번만 남긴다."""
    return sorted(set(_ID.findall(page)), key=int)


def normalize(page: str, wr_id: str, *, today: date) -> dict | None:
    m = _SUBJECT.search(page)
    if not m:
        return None
    # 제목에 <강좌 이름> 같은 꺾쇠가 들어 있어 꼬리표 제거를 거치지 않고 읽는다.
    subject = " ".join(html.unescape(m.group(1)).split())
    library = None
    tail = _TAIL.search(subject)
    if tail:                                   # 제목 끝의 '( 도서관 이름 )'
        library, subject = tail.group(1), subject[: tail.start()].strip()
    fields = {n.clean(k): n.clean(v) for k, v in _FIELD.findall(page)}

    period = (fields.get("강좌기간") or "").split("~")
    apply = (fields.get("신청기간") or "").split("~")
    start, end = n.parse_date(period[0]), n.parse_date(period[-1])
    if not subject or not start or not end or start > end:
        return None
    if end < config.BACKFILL_FROM:
        return None

    hours = fields.get("강좌시간")
    if hours and re.fullmatch(r"00:00\s*~\s*00:00", hours):
        hours = None                           # 시간을 넣지 않은 글의 기본값
    days = fields.get("강좌요일")
    time_text = " / ".join(x for x in (hours, days) if x) or None

    body = _BODY.search(page)
    body_text = n.clean(body.group(1)) if body else None
    phones = set(_PHONE.findall(body_text or ""))
    place_text = fields.get("강좌장소") or library
    thumb = _THUMB.search(page)

    draft = {
        "region_id": config.REGION_ID,
        "source_id": SOURCE_ID,
        "external_id": wr_id,
        "category": "public_event",
        "subtype": "도서관 프로그램",
        "title": subject,
        "start_date": start,
        "end_date": end,
        "time_text": time_text,
        "place_text": place_text,
        "organizer": library or "종로구립도서관",
        "target_text": None,
        "cost_text": None,
        "apply_start": n.parse_date(apply[0]),
        "apply_end": n.parse_date(apply[-1]),
        "apply_method": None,
        "contact": n.org_phone(phones.pop()) if len(phones) == 1 else None,
        "verify_level": "confirmed",
        "poster_status": "link_only" if thumb else "missing",
        "poster_source": thumb.group(1) if thumb else None,
        "interests": ["독서"],
        "target_ages": [],
        "_link": detail_url(wr_id),
        "_place": None,                         # 작업 단계에서 장소 사전의 이름과 맞춘다
        "_library": library,
        "_details": n.detail_lines([("content", body_text)]),
        "_raw": {"wr_id": wr_id, "subject": subject, "fields": fields, "body": body_text},
    }
    return n.finish(draft, today=today)


def fetch_drafts(fetcher: Fetcher, *, today: date, limit: int = 0) -> tuple[list[dict], int]:
    """이번 달·다음 달 달력에서 글을 찾아 상세를 받는다. (초안들, 읽지 못한 글 수)"""
    next_month = date(today.year + (today.month == 12), today.month % 12 + 1, 1)
    ids: set[str] = set()
    for month in (today, next_month):
        ids |= set(list_ids(fetcher.get(month_url(month), kind="web").text))
    todo = sorted(ids, key=int)
    if limit:
        todo = todo[-limit:]
    print(f"[{SOURCE_ID}] 달력에서 찾은 글 {len(ids)}건, 받을 글 {len(todo)}건")
    drafts, skipped = [], 0
    for wr_id in todo:
        resp = fetcher.get(detail_url(wr_id), kind="web")
        draft = normalize(resp.text, wr_id, today=today) if resp.status_code == 200 else None
        if draft:
            drafts.append(draft)
        else:
            skipped += 1
    return drafts, skipped
