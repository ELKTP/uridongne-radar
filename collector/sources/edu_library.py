"""경기도교육청·인천광역시교육청 도서관의 강좌·독서문화행사 (lib.goe.go.kr, lib.ice.go.kr).

두 곳이 같은 강좌 신청 프로그램(module/teach)을 쓴다. 화면 생김새만 달라 읽는 법을 둘로 나눴다.

실사 (2026-12-08, tests/fixtures/goe-library/, tests/fixtures/ice-library/)
- robots.txt: 경기는 자료 검색·관리 화면만, 인천은 /cms/ 만 막는다. 강좌 목록은 허용이다.
- 경기: 통합 목록(indexAll.do) 한 곳에 11개 도서관의 강좌가 모여 있다. 한 쪽 10건, viewPage 로 넘긴다.
  끝난 강좌가 섞여 있어, 끝나지 않은 줄이 없는 쪽이 두 번 이어지면 멈춘다 (메뉴마다 최대 30쪽).
- 인천: 도서관마다 목록(index.do)이 따로 있고 한 화면에 모두 나온다 (8곳, 요청 8건).
- 목록에 제목·대상·강좌기간·접수기간·접수상태가 다 있어 상세 화면은 열지 않는다.
- 강사명 칸은 읽지 않는다 (개인 이름은 싣지 않는다). 방 이름은 화면에 나오지 않아 장소는 도서관 이름으로 둔다.
- 도서관이 있는 시·군·구는 각 도서관 누리집 아래쪽의 주소로 확인했다.
"""

from __future__ import annotations

import html
import re
from datetime import date

from collector.common.http import Fetcher
from collector.sources import _normalize as n

_COMMENT = re.compile(r"<!--.*?-->", re.S)
_TAG = re.compile(r"<[^>]+>")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_CLOCK = re.compile(r"(\d{1,2}:\d{2})\s*~\s*(\d{1,2}:\d{2})")
_CATEGORY = re.compile(r'class="ca ty2">([^<]*)<')


def _text(fragment: str | None) -> str | None:
    text = " ".join(html.unescape(_TAG.sub(" ", fragment or "")).split())
    return text or None


def _draft(*, source_id: str, region_id: str, external_id: str, library: str, title: str | None,
           period: str, apply: str, target: str | None, category: str | None, status: str | None,
           link: str, interests: list[str], today: date, place_key: str | None = None) -> dict | None:
    days, applies = _DATE.findall(period), _DATE.findall(apply)
    if not title or not days:
        return None
    start, end = n.parse_date(days[0]), n.parse_date(days[-1])
    if not start or not end or start > end or end < today:
        return None
    clock = _CLOCK.search(period)
    draft = {
        "region_id": region_id,
        "source_id": source_id,
        "external_id": external_id,
        "category": "public_event",
        "subtype": "도서관 프로그램",
        "title": title,
        "start_date": start,
        "end_date": end,
        "time_text": f"{clock.group(1)}~{clock.group(2)}" if clock else None,
        "place_text": library,
        "organizer": library,
        "target_text": target,
        "cost_text": None,
        "apply_start": n.parse_date(applies[0]) if applies else None,
        "apply_end": n.parse_date(applies[-1]) if applies else None,
        "apply_method": f"{library} 누리집에서 접수" if applies else None,
        "contact": None,
        "verify_level": "confirmed",
        "poster_status": "missing",
        "poster_source": None,
        "interests": interests,
        "target_ages": [],
        "_link": link,
        "_place": None,                         # 작업 단계에서 장소 사전의 이름과 맞춘다
        "_library": place_key or library,     # 장소 사전에서 찾을 이름
        "_details": n.detail_lines([("content", category)]),
        "_raw": {"id": external_id, "title": title, "library": library, "category": category, "status": status,
                 "period": _text(period), "apply": _text(apply), "target": target},
    }
    return n.finish(draft, today=today)


# ── 경기도교육청 ─────────────────────────────────────────────────────────────

_GOE_LIB = re.compile(r'homepage_id: "(h\d+)", homepage_name: "([^"]+)", context_path: "([^"]+)"')
_GOE_ROW = re.compile(r'<tr class="status_\d+">(.*?)</tr>', re.S)
_GOE_KEYS = re.compile(r'class="detail-btn" keyValue1="(\d+)"\s+keyValue2="\d+" keyValue3="(\d+)"[^>]*?keyValue6="(h\d+)">(.*?)</a>',
                       re.S)
_GOE_TARGET = re.compile(r'<span class="con">\s*대상\s*:(.*?)</span>', re.S)
_GOE_CELL = re.compile(r'<td data-th="([^"]+)"[^>]*>(.*?)</td>', re.S)
# 도서관 이름에 들어 있는 낱말 → (지역, 장소 사전에 있는 이름). 중앙도서관과 평생학습관은 수원에 있다.
# 장소 사전(문화시설 공공 자료)에는 이 도서관들이 이름을 바꾸기 전의 표기로 들어 있다.
_GOE_REGION = {
    "중앙": ("gyeonggi-suwon", "경기중앙교육도서관"), "평생학습관": ("gyeonggi-suwon", "경기평생교육학습관"),
    "성남": ("gyeonggi-seongnam", "경기성남교육도서관"), "과천": ("gyeonggi-gwacheon", "경기과천교육도서관"),
    "화성": ("gyeonggi-hwaseong", "경기화성교육도서관"), "의정부": ("gyeonggi-uijeongbu", "경기의정부교육도서관"),
    "평택": ("gyeonggi-pyeongtaek", "경기평택교육도서관"), "포천": ("gyeonggi-pocheon", "경기도립포천도서관"),
    "광주": ("gyeonggi-gwangju", "경기광주교육도서관"), "김포": ("gyeonggi-gimpo", "경기김포교육도서관"),
    "여주": ("gyeonggi-yeoju", "경기여주가남교육도서관"),
}


class _Goe:
    SOURCE_ID = "goe-library"
    BASE = "https://lib.goe.go.kr"
    MAX_PAGES = 30
    # 메뉴 번호 → (분류 번호 목록, 관심사)
    MENUS = {
        29: ("10,11,12,23,14,16,19,21,5,22,1,2,3,4,27,28,25,26,50", ["교육"]),      # 평생교육강좌
        32: ("13,24,15,17,18,20,6,54,55,56,57", ["독서"]),                          # 독서문화행사
        92: ("62,63,64,65,66,67,68,69,71,75", ["교육"]),                            # 학부모독서아카데미
    }

    def list_url(self, menu: int, page: int) -> str:
        return (f"{self.BASE}/lib/module/teach/indexAll.do?menu_idx={menu}"
                f"&search_large_code_list={self.MENUS[menu][0]}&viewPage={page}")

    def parse(self, page: str, menu: int, *, today: date) -> tuple[list[dict], int, int]:
        """목록 한 쪽 → (초안들, 줄 수, 읽지 못한 줄 수)."""
        page = _COMMENT.sub("", page)
        libs = {hid: (name, path) for hid, name, path in _GOE_LIB.findall(page)}
        rows = _GOE_ROW.findall(page)
        drafts, bad = [], 0
        for row in rows:
            keys = _GOE_KEYS.search(row)
            cells = dict(_GOE_CELL.findall(row))
            name, path = libs.get(keys.group(3), (None, None)) if keys else (None, None)
            region, old_name = next((v for word, v in _GOE_REGION.items() if word in (name or "")), (None, None))
            if not keys or not region or "강좌기간" not in cells:
                bad += 1
                continue
            target, category = _GOE_TARGET.search(row), _CATEGORY.search(row)
            d = _draft(
                source_id=self.SOURCE_ID, region_id=region, external_id=f"{keys.group(3)}-{keys.group(2)}",
                library=name, title=_text(keys.group(4)), period=cells["강좌기간"], apply=cells.get("접수기간", ""),
                target=_text(target.group(1)) if target else None,
                category=_text(category.group(1)) if category else None, status=_text(cells.get("접수상태")),
                link=(f"{self.BASE}/{path}/module/teach/detail.do?homepage_id={keys.group(3)}&group_idx={keys.group(1)}"
                      f"&teach_idx={keys.group(2)}&menu_idx=0&category_idx=0&large_category_idx=0"),
                interests=self.MENUS[menu][1], today=today, place_key=old_name)
            if d:
                drafts.append(d)
        return drafts, len(rows), bad

    def fetch_drafts(self, fetcher: Fetcher, *, today: date, limit: int = 0) -> tuple[list[dict], int]:
        found: dict[str, dict] = {}
        skipped = 0
        for menu in self.MENUS:
            quiet = 0
            for page_no in range(1, self.MAX_PAGES + 1):
                drafts, rows, bad = self.parse(fetcher.get(self.list_url(menu, page_no), kind="web").text, menu, today=today)
                skipped += bad
                found.update((d["external_id"], d) for d in drafts)
                quiet = 0 if drafts else quiet + 1
                if rows < 10 or quiet >= 2 or (limit and len(found) >= limit):
                    break
        out = list(found.values())
        return (out[:limit] if limit else out), skipped


# ── 인천광역시교육청 ─────────────────────────────────────────────────────────

_ICE_HEAD = re.compile(r'class="name toggle-btn" keyValue1="\d+" keyValue2="\d+" keyValue3="(\d+)">(.*?)</a>', re.S)
_ICE_FIELD = re.compile(r"<label>([^<]*)</label>\s*:(.*?)</div>", re.S)
_ICE_STATUS = re.compile(r'<div class="stat">.*?<span>([^<]*)</span>', re.S)


class _Ice:
    SOURCE_ID = "ice-library"
    BASE = "https://lib.ice.go.kr"
    # (주소의 도서관 자리, 강좌 목록의 메뉴 번호, 이름, 지역)
    LIBS = [
        ("bupyeong", 85, "인천광역시교육청부평도서관", "incheon-bupyeong"),
        ("gyeyang", 222, "인천광역시교육청계양도서관", "incheon-gyeyang"),
        ("hwadojin", 85, "인천광역시교육청화도진도서관", "incheon-jemulpo"),
        ("juan", 85, "인천광역시교육청주안도서관", "incheon-michuhol"),
        ("jungang", 83, "인천광역시교육청중앙도서관", "incheon-namdong"),
        ("seogu", 85, "인천광역시교육청서구도서관", "incheon-seohae"),
        ("shintree", 179, "인천광역시교육청신트리도서관", "incheon-bupyeong"),
        ("yeonsu", 83, "인천광역시교육청연수도서관", "incheon-yeonsu"),
    ]

    def list_url(self, path: str, menu: int) -> str:
        return f"{self.BASE}/{path}/module/teach/index.do?menu_idx={menu}"

    def parse(self, page: str, lib: tuple, *, today: date) -> tuple[list[dict], int]:
        """한 도서관의 목록 → (초안들, 읽지 못한 항목 수)."""
        path, menu, name, region = lib
        drafts, bad = [], 0
        for item in _COMMENT.sub("", page).split('<div class="item">')[1:]:
            head = _ICE_HEAD.search(item)
            fields = {(_text(k) or ""): v for k, v in _ICE_FIELD.findall(item)}
            if not head or "강의기간" not in fields:
                bad += 1
                continue
            category, status = _CATEGORY.search(item), _ICE_STATUS.search(item)
            d = _draft(
                source_id=self.SOURCE_ID, region_id=region, external_id=f"{path}-{head.group(1)}", library=name,
                title=_text(head.group(2)), period=fields["강의기간"], apply=fields.get("접수기간", ""),
                target=_text(fields.get("모집대상")), category=_text(category.group(1)) if category else None,
                status=_text(status.group(1)) if status else None,
                link=f"{self.list_url(path, menu)}#{head.group(1)}", interests=["교육"], today=today)
            if d:
                drafts.append(d)
        return drafts, bad

    def fetch_drafts(self, fetcher: Fetcher, *, today: date, limit: int = 0) -> tuple[list[dict], int]:
        out, skipped = [], 0
        for lib in self.LIBS:
            drafts, bad = self.parse(fetcher.get(self.list_url(lib[0], lib[1]), kind="web").text, lib, today=today)
            out += drafts
            skipped += bad
            if limit and len(out) >= limit:
                break
        return (out[:limit] if limit else out), skipped


GOE, ICE = _Goe(), _Ice()
BOARDS = [GOE, ICE]
