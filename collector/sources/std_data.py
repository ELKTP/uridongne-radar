"""공공데이터포털 전국 표준데이터 3종: 공연행사, 문화축제, 평생학습강좌 (api.data.go.kr/openapi).

실제 응답으로 확인한 것 (2026-12-08, tests/fixtures/api/std.*.json)
- 주소: http://api.data.go.kr/openapi/<이름>?serviceKey=&pageNo=&numOfRows=&type=json
  응답은 {"header": …, "body": {"items": {"item": [...]}, "totalCount": "…"}} 꼴이다.
- 지자체가 올린 전국 자료가 한 목록에 지난 것까지 모두 들어 있다(공연행사 약 1만, 축제 약 1천4백, 강좌 약 3만 행).
  날짜로 걸러 받는 방법은 확인하지 못해, 전부 받아 수도권의 끝나지 않은 것만 남긴다 (하루 요청 약 45건).
- 글 번호가 없다. 이름·시작일·장소·등록 기관으로 번호를 만든다.
- 원문 주소(homepageUrl)가 없는 행은 원문 링크를 달 수 없어 넣지 않는다.
- 공연행사·축제에는 위도·경도가 있다. 강좌에는 없어 지도에는 장소 사전과 이름이 맞을 때만 찍힌다.
"""

from __future__ import annotations

import hashlib
from datetime import date
from urllib.parse import unquote

from collector.common import config, regions
from collector.common.http import Fetcher
from collector.sources import _normalize as n

BASE = "http://api.data.go.kr/openapi/"
PAGE = 1000


def _rows(fetcher: Fetcher, name: str) -> list[dict]:
    key = unquote(config.require("DATA_GO_KR_KEY"))
    rows, page, total = [], 1, None
    while total is None or len(rows) < total:
        data = fetcher.get(BASE + name, {"serviceKey": key, "pageNo": page, "numOfRows": PAGE, "type": "json"},
                           kind="api").json()
        resp = data.get("response") or data
        if (resp.get("header") or {}).get("resultCode") != "00":
            raise RuntimeError(f"표준데이터 {name}: 예상과 다른 응답 {str(resp.get('header'))[:120]}")
        body = resp.get("body") or {}
        total = int(body.get("totalCount") or 0)
        items = body.get("items") or []
        got = (items.get("item") or []) if isinstance(items, dict) else items
        if not got:
            break
        rows += got
        page += 1
    return rows


def region_of(row: dict, address_keys: tuple[str, ...]) -> str | None:
    """주소의 앞 낱말(시·도와 시군구)로 지역을 정한다. 주소가 없으면 자료를 올린 기관 이름으로."""
    for key in (*address_keys, "insttNm"):
        rid = regions.of_org(" ".join((row.get(key) or "").split()[:3]))
        if rid and "-" in rid:
            return rid
    return None


def _link(row: dict) -> str | None:
    parts = (row.get("homepageUrl") or "").split()
    if not parts:
        return None
    url = parts[0]
    return n.usable_link(url if url.startswith("http") else "http://" + url)


def _id(*parts) -> str:
    return hashlib.sha1("|".join(str(p or "") for p in parts).encode()).hexdigest()[:16]


def _money(value) -> str | None:
    text = n.clean(value)
    if text is None:
        return None
    return "무료" if text == "0" else (f"{int(text):,}원" if text.isdigit() else text)


class _Source:
    """collect_apis 가 모듈처럼 쓰는 출처 하나."""

    SOURCE_ID = ""
    NAME = ""
    START, END = "", ""
    ADDRESS: tuple[str, ...] = ()

    def keep(self, row: dict, today: str) -> bool:
        return (row.get(self.END) or "") >= today and region_of(row, self.ADDRESS) is not None

    def fetch(self, fetcher: Fetcher) -> list[dict]:
        today = f"{config.today_kst():%Y-%m-%d}"
        rows = _rows(fetcher, self.NAME)
        live = [r for r in rows if self.keep(r, today)]
        print(f"    {self.SOURCE_ID}: 전국 {len(rows)}행 중 수도권의 끝나지 않은 것 {len(live)}행")
        return live

    def prepare(self, drafts: list[dict], places: list[dict], items: list[dict]) -> list[dict]:
        return n.drop_known(drafts, items, self.SOURCE_ID)

    def _base(self, row: dict, *, title, today: date) -> dict | None:
        region_id = region_of(row, self.ADDRESS)
        title, link = n.clean(title), _link(row)
        start, end = n.parse_date(row.get(self.START)), n.parse_date(row.get(self.END))
        if not region_id or not title or not link or not start or not end or start > end or end < today:
            return None
        return {
            "region_id": region_id, "source_id": self.SOURCE_ID, "category": "public_event",
            "title": title, "start_date": start, "end_date": end,
            "apply_start": None, "apply_end": None, "apply_method": None, "target_text": None,
            "verify_level": "confirmed",        # 지자체가 공공데이터포털에 올린 등록 정보
            "poster_status": "missing", "poster_source": None, "target_ages": [],
            "_link": link, "_place": None, "_details": [], "_raw": row,
        }


class _Event(_Source):
    SOURCE_ID = "api-std-event"
    NAME = "tn_pubr_public_pblprfr_event_info_api"
    START, END = "eventStartDate", "eventEndDate"
    ADDRESS = ("rdnmadr", "lnmadr")

    def normalize(self, row: dict, *, today: date) -> dict | None:
        d = self._base(row, title=row.get("eventNm"), today=today)
        if not d:
            return None
        place = n.clean(row.get("opar"))
        d |= {
            "external_id": _id(d["title"], d["start_date"], place, row.get("insttCode"), row.get("eventStartTime")),
            "subtype": "공연·행사",
            "time_text": n.clock_text(row.get("eventStartTime"), row.get("eventEndTime")),
            "place_text": place,
            "organizer": n.clean(row.get("mnnstNm")) or n.clean(row.get("auspcInsttNm")),
            "target_text": n.clean(row.get("entncAge")),
            "cost_text": n.clean(row.get("admfee")) or n.clean(row.get("chrgeInfo")),
            "contact": n.org_phone(row.get("phoneNumber")),
            "interests": ["문화"],
            "_place": n.place_draft(d["region_id"], place, row.get("latitude"), row.get("longitude"), "public_data"),
            "_details": n.detail_lines([("content", row.get("eventCo")), ("content", row.get("atpn"))]),
        }
        return n.finish(d, today=today)


class _Festival(_Source):
    SOURCE_ID = "api-std-festival"
    NAME = "tn_pubr_public_cltur_fstvl_api"
    START, END = "fstvlStartDate", "fstvlEndDate"
    ADDRESS = ("rdnmadr", "lnmadr")

    def normalize(self, row: dict, *, today: date) -> dict | None:
        d = self._base(row, title=row.get("fstvlNm"), today=today)
        if not d:
            return None
        place = n.clean((row.get("opar") or "").replace("+", ", "))
        d |= {
            "external_id": _id(d["title"], d["start_date"], place, row.get("insttCode")),
            "subtype": "축제",
            "time_text": None,
            "place_text": place,
            "organizer": n.clean((row.get("mnnstNm") or row.get("auspcInsttNm") or "").replace("+", ", ")),
            "cost_text": None,
            "contact": n.org_phone(row.get("phoneNumber")),
            "interests": ["문화"],
            "_place": n.place_draft(d["region_id"], place, row.get("latitude"), row.get("longitude"), "public_data"),
            "_details": n.detail_lines([("content", (row.get("fstvlCo") or "").replace("+", ", "))]),
        }
        return n.finish(d, today=today)


class _Course(_Source):
    SOURCE_ID = "api-std-course"
    NAME = "tn_pubr_public_lftm_lrn_lctre_api"
    START, END = "edcStartDay", "edcEndDay"
    ADDRESS = ("edcRdnmadr",)

    def keep(self, row: dict, today: str) -> bool:
        # 온라인 강좌는 동네 행사가 아니다. 접수가 끝난 강좌, 접수 기간이 없는데 이미 시작한 강좌도 넣지 않는다(지금 신청할 수 없음).
        return (super().keep(row, today) and "오프라인" in (row.get("edcMthType") or "오프라인")
                and (row.get("rceptEndDate") or row.get(self.START) or "") >= today)

    def normalize(self, row: dict, *, today: date) -> dict | None:
        d = self._base(row, title=row.get("lctreNm"), today=today)
        if not d:
            return None
        place = n.clean(row.get("edcPlace"))
        clock = n.clock_text(row.get("edcStartTime"), row.get("edcColseTime"))
        d |= {
            "external_id": _id(d["title"], d["start_date"], place, row.get("insttCode"), row.get("edcStartTime")),
            "subtype": "평생학습 강좌",
            "time_text": " ".join(x for x in (n.clean(row.get("operDay")), clock) if x) or None,
            "place_text": place,
            "organizer": n.clean(row.get("operInstitutionNm")),
            "target_text": n.clean(row.get("edcTrgetType")),
            "cost_text": _money(row.get("lctreCost")),
            "apply_start": n.parse_date(row.get("rceptStartDate")),
            "apply_end": n.parse_date(row.get("rceptEndDate")),
            "apply_method": n.clean((row.get("rceptMthType") or "").replace("+", ", ")),
            "contact": n.org_phone(row.get("operPhoneNumber")),
            "interests": ["교육"],
            "_details": n.detail_lines([("content", row.get("lctreCo"))]),
        }
        return n.finish(d, today=today)


SOURCES = [_Event(), _Festival(), _Course()]
