"""경기도 시 문화재단의 공연·전시 목록: 안양문화예술재단(ayac.or.kr), 군포문화재단(gunpocf.or.kr).

실사 (2026-12-08, tests/fixtures/ayac/, tests/fixtures/gunpocf/)
- 안양: robots.txt 는 전체 허용. 달마다 목록(calendarList?year=&month=)이 따로 있어 이번 달부터 석 달을 읽는다(요청 3건).
  목록에 제목·공연장·기간·분류·포스터가 있고, 상세 주소가 글 번호형이다.
- 군포: robots.txt 는 묻고 답하기 게시판만 막는다. 목록 첫 쪽(10건)에 다가오는 공연·전시가 새 글부터 나온다(요청 1건).
  상세 화면은 스크립트로만 열려 주소를 알 수 없어, 원문 링크는 목록 주소로 둔다.
- 두 재단의 공연장은 모두 그 시 안에 있어 지역은 시로 고정한다.
"""

from __future__ import annotations

import html
import re
from datetime import date

from collector.common.http import Fetcher
from collector.sources import _normalize as n

_TAG = re.compile(r"<[^>]+>")


def _text(fragment: str | None) -> str | None:
    text = " ".join(html.unescape(_TAG.sub(" ", fragment or "")).split())
    return text or None


def _draft(*, source_id: str, region_id: str, external_id: str, title: str | None, period: str | None,
           place: str | None, hall: str, organizer: str, subtype: str | None, image: str | None, link: str,
           today: date) -> dict | None:
    days = (period or "").split("~")
    start, end = n.parse_date(days[0]), n.parse_date(days[-1])
    if not title or not start or not end or start > end or end < today:
        return None
    draft = {
        "region_id": region_id, "source_id": source_id, "external_id": external_id,
        "category": "public_event", "subtype": subtype or "공연·전시", "title": title,
        "start_date": start, "end_date": end, "time_text": None, "place_text": place or hall,
        "organizer": organizer, "target_text": None, "cost_text": None,
        "apply_start": None, "apply_end": None, "apply_method": None, "contact": None,
        "verify_level": "confirmed",
        "poster_status": "link_only" if image else "missing", "poster_source": image,
        "interests": ["문화"], "target_ages": [],
        "_link": link, "_place": None, "_library": hall, "_details": [],
        "_raw": {"id": external_id, "title": title, "period": period, "place": place, "subtype": subtype},
    }
    return n.finish(draft, today=today)


# ── 안양문화예술재단 ─────────────────────────────────────────────────────────

_AY_ITEM = re.compile(r'<a class="ticketing-list-item" href="[^"]*performanceNo=(\d+)[^"]*"[^>]*>(.*?)</a>', re.S)
_AY_TITLE = re.compile(r"<figcaption>(.*?)</figcaption>", re.S)
_AY_HALL = re.compile(r"</figure>\s*<p>(.*?)</p>", re.S)
_AY_DATE = re.compile(r'<dd class="date">(.*?)</dd>', re.S)
_AY_KIND = re.compile(r'<dd class="category">(.*?)</dd>', re.S)
_AY_IMG = re.compile(r'<img src="(https://ayac\.or\.kr[^"]*/storage/[^"]+)"')


class _Anyang:
    SOURCE_ID = "ayac"
    BASE = "https://ayac.or.kr/base/ayac/performance"

    def list_url(self, year: int, month: int) -> str:
        return f"{self.BASE}/calendarList?menuLevel=2&menuNo=1&year={year}&month={month}&currentDate=1"

    def parse(self, page: str, *, today: date) -> tuple[list[dict], int]:
        drafts, bad = [], 0
        for no, block in _AY_ITEM.findall(page):
            title, hall, period = _AY_TITLE.search(block), _AY_HALL.search(block), _AY_DATE.search(block)
            kind, image = _AY_KIND.search(block), _AY_IMG.search(block)
            if not title or not period:
                bad += 1
                continue
            place = _text(hall.group(1)) if hall else None
            d = _draft(source_id=self.SOURCE_ID, region_id="gyeonggi-anyang", external_id=no,
                       title=_text(title.group(1)), period=_text(period.group(1)), place=place,
                       hall="평촌아트홀" if "평촌" in (place or "") else "안양아트센터", organizer="안양문화예술재단",
                       subtype=_text(kind.group(1)) if kind else None,
                       image=image.group(1).replace(":443", "") if image else None,
                       link=f"{self.BASE}/read?performanceNo={no}&menuLevel=2&menuNo=1", today=today)
            if d:
                drafts.append(d)
        return drafts, bad

    def fetch_drafts(self, fetcher: Fetcher, *, today: date, limit: int = 0) -> tuple[list[dict], int]:
        found: dict[str, dict] = {}
        skipped = 0
        for step in range(3):
            year, month = today.year + (today.month - 1 + step) // 12, (today.month - 1 + step) % 12 + 1
            drafts, bad = self.parse(fetcher.get(self.list_url(year, month), kind="web").text, today=today)
            skipped += bad
            found.update((d["external_id"], d) for d in drafts)
        out = list(found.values())
        return (out[:limit] if limit else out), skipped


# ── 군포문화재단 ─────────────────────────────────────────────────────────────

_GP_ITEM = re.compile(r'<div class="gallery-item[^"]*">(.*?)</figure>', re.S)
_GP_HEAD = re.compile(r"<figcaption[^>]*><a href=\"javascript:fnGoDetPage\('(\d+)', '(\w+)'\)\">(.*?)</a>", re.S)
_GP_DATE = re.compile(r'<p class="date">(.*?)</p>', re.S)
_GP_GROUP = re.compile(r'<p class="group">(.*?)</p>', re.S)
_GP_IMG = re.compile(r'<img src="(/upload/[^"]+)"')


class _Gunpo:
    SOURCE_ID = "gunpocf"
    BASE = "https://www.gunpocf.or.kr"
    LIST = "https://www.gunpocf.or.kr/cf/pblprfr/advantkList"

    def parse(self, page: str, *, today: date) -> tuple[list[dict], int]:
        drafts, bad = [], 0
        for block in _GP_ITEM.findall(page):
            head, period, group = _GP_HEAD.search(block), _GP_DATE.search(block), _GP_GROUP.search(block)
            if not head or not period:
                bad += 1
                continue
            where, _, kind = ((_text(group.group(1)) if group else None) or "").partition("/")
            image = _GP_IMG.search(block)
            d = _draft(source_id=self.SOURCE_ID, region_id="gyeonggi-gunpo", external_id=f"{head.group(2)}-{head.group(1)}",
                       title=_text(head.group(3)), period=_text(period.group(1)), place=where.strip() or None,
                       hall="군포문화예술회관", organizer="군포문화재단", subtype=kind.strip() or None,
                       image=self.BASE + image.group(1) if image else None,
                       link=f"{self.LIST}#{head.group(1)}", today=today)
            if d:
                drafts.append(d)
        return drafts, bad

    def fetch_drafts(self, fetcher: Fetcher, *, today: date, limit: int = 0) -> tuple[list[dict], int]:
        drafts, bad = self.parse(fetcher.get(self.LIST, kind="web").text, today=today)
        return (drafts[:limit] if limit else drafts), bad


ANYANG, GUNPO = _Anyang(), _Gunpo()
BOARDS = [ANYANG, GUNPO]
