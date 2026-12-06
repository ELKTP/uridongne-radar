"""서대문문화체육회관 공연안내 (cs.sscmc.or.kr/sdmcs/11, 글 번호형). 서대문구도시관리공단이 운영한다.

실사 (2026-12-06, tests/fixtures/seodaemun-culture-hall/)
- robots.txt 는 전부 허용이다 (공단 본 누리집 www.sscmc.or.kr 의 /bbs/ 불허와는 다른 호스트).
- 목록은 새 글이 앞에 오고 한 쪽에 8건이다. 끝나지 않은 글이 있는 쪽까지만 넘긴다 (최대 3쪽).
- 상세 화면의 정해진 칸: 기간, 연령, 티켓 정보, 예매방법. 이 칸들은 규칙으로 읽는다.
  장소와 문의 전화는 칸이 없어 본문의 '장 소:', '문 의:' 줄이 있을 때만 그 줄을 그대로 읽는다.
- 예매는 바깥 예매처에서 한다. 예매처 화면은 열지 않는다.
"""

from __future__ import annotations

import html
import re
from datetime import date

from collector.common import config
from collector.common.http import Fetcher
from collector.sources import _normalize as n

SOURCE_ID = "seodaemun-facilities"
REGION_ID = "seoul-seodaemun"
BASE = "https://cs.sscmc.or.kr/sdmcs/11"
HALL = "서대문문화체육회관"
PER_PAGE = 8
MAX_PAGES = 3

_ITEM = re.compile(r'<li class="item">\s*<a href="\?action=read&amp;action-value=([\d.]+)[^"]*">(.*?)</a>\s*</li>', re.S)
_DATE_P = re.compile(r'<p class="date">(.*?)</p>', re.S)
_TITLE = re.compile(r'<p class="tit_26">(.*?)(?:<em|</p>)', re.S)
_PAIR = re.compile(r"<dl>\s*<dt>([^<]+)</dt>\s*<dd>(.*?)</dd>\s*</dl>", re.S)
_BODY = re.compile(r'<div class="board_content content_editor">(.*?)</div>\s*</div>\s*</div>\s*<hr>', re.S)
_IMG = re.compile(r'<img[^>]+src="(/[Ff]ile/Download/[0-9a-f]+)"')
_LINK_TEXT = re.compile(r"<a\b.*?</a>", re.S)
_PLACE_LINE = re.compile(r"^장\s*소\s*[:：]\s*(.+)$", re.M)
_ASK_LINE = re.compile(r"^문\s*의\s*[:：]\s*(.+)$", re.M)


def list_url(page: int = 1) -> str:
    return f"{BASE}?page={page}"


def detail_url(idx: str) -> str:
    return f"{BASE}?action=read&action-value={idx}"


def _clean_keep_brackets(value: str) -> str | None:
    """본문의 '&lt;호두까기 인형&gt;' 같은 꺾쇠 제목이 HTML 꼬리표로 오인돼 지워지지 않게 한다."""
    text = n.clean(value.replace("&lt;", "").replace("&gt;", ""))
    return text.replace("", "<").replace("", ">") if text else None


def list_rows(page: str) -> list[tuple[str, date | None]]:
    """목록 한 쪽에서 (글 번호, 끝나는 날)을 뽑는다."""
    rows = []
    for idx, block in _ITEM.findall(page):
        when = _DATE_P.search(block)
        rows.append((idx, n.last_date(n.clean(when.group(1)).replace("-", ".")) if when else None))
    return rows


def normalize(page: str, idx: str, *, today: date) -> dict | None:
    head = _TITLE.search(page)
    if not head:
        return None
    title = " ".join(html.unescape(re.sub(r"<[^>]+>", "", head.group(1))).split())
    fields = {}
    for key, value in _PAIR.findall(page):
        text = n.clean(_LINK_TEXT.sub("", value))
        if text:
            fields[key.strip()] = " ".join(text.split())

    # '2026.12.24 ~ 2026.12.25 / 12.24.(목) 19:30 / 12.25.(금) 14시, 17시' → 기간과 회차 시각
    period_text, _, times = (fields.get("기간") or "").partition("/")
    period = [d for d in (n.parse_date(p) for p in period_text.split("~")) if d]
    if not title or not period or period[0] > period[-1]:
        return None
    if period[-1] < config.BACKFILL_FROM:
        return None

    body = _BODY.search(page)
    body_text = _clean_keep_brackets(body.group(1)) if body else None
    place = _PLACE_LINE.search(body_text or "")
    ask = _ASK_LINE.search(body_text or "")
    image = _IMG.search(page[head.start():])

    draft = {
        "region_id": REGION_ID,
        "source_id": SOURCE_ID,
        "external_id": f"show-{idx}",
        "category": "public_event",
        "subtype": "공연",
        "title": title,
        "start_date": period[0],
        "end_date": period[-1],
        "time_text": " ".join(times.split()) or None,
        "place_text": " ".join(place.group(1).split()) if place else HALL,
        "organizer": HALL,
        "target_text": fields.get("연령"),
        "cost_text": fields.get("티켓 정보"),
        "apply_start": None,
        "apply_end": None,
        "apply_method": fields.get("예매방법"),
        "contact": n.org_phone(ask.group(1)) if ask else None,
        "verify_level": "confirmed",
        "poster_status": "link_only" if image else "missing",
        "poster_source": "https://cs.sscmc.or.kr" + image.group(1) if image else None,
        "interests": ["문화"],
        "target_ages": [],
        "_link": detail_url(idx),
        "_place": None,                         # 작업 단계에서 장소 사전의 이름과 맞춘다
        "_library": HALL,
        "_details": n.detail_lines([("content", body_text)]),
        "_raw": {"idx": idx, "title": title, "body": body_text, "fields": fields},
    }
    return n.finish(draft, today=today)


def fetch_drafts(fetcher: Fetcher, *, today: date, limit: int = 0) -> tuple[list[dict], int]:
    """목록에서 끝나지 않은 글을 찾아 상세를 받는다. (초안들, 읽지 못한 글 수)"""
    todo: list[str] = []
    for page_no in range(1, MAX_PAGES + 1):
        rows = list_rows(fetcher.get(list_url(page_no), kind="web").text)
        alive = [idx for idx, end in rows if (end is None or end >= today) and idx not in todo]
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
