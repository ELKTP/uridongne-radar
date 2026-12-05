"""문화포털 '한눈에보는문화정보' (한국문화정보원, 공공데이터포털 B553457/cultureinfo).

실제 응답으로 확인한 것 (2026-12-05)
- 목록(period2): from·to 는 'YYYYMMDD', 쪽은 PageNo·numOfrows. 응답은 XML 이다.
  칸: serviceName(공연·전시), seq, title, startDate, endDate, place, realmName, area(서울), sigungu(종로구), gpsX(경도), gpsY(위도)
- 상세(detail2?seq=): 위에 더해 price, contents1, url(원문·예매 안내 주소), phone, placeUrl, placeAddr, placeSeq
- 전국 자료다. 수도권(서울·경기·인천)만 넣는다.

목록에는 원문 주소가 없어 상세를 한 건씩 불러야 한다. 호출 수를 아끼려고 처음 보는 글만 상세를 부른다
(한 번 실행에 MAX_DETAILS 건까지. 나머지는 다음 실행에서 이어 간다). 이미 넣은 글의 변경은 따라가지 못한다.
"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from urllib.parse import unquote

from collector.common import config, regions
from collector.common.http import Fetcher
from collector.sources import _normalize as n

SOURCE_ID = "api-culture-portal"
BASE = "https://apis.data.go.kr/B553457/cultureinfo"
PAGE, MAX_DETAILS, DAYS_AHEAD = 100, 250, 90
AREA_HEAD = {"서울": "서울특별시", "경기": "경기도", "인천": "인천광역시"}
# 공공이 운영하는 곳으로 볼 수 있는 장소 이름. 그 밖의 공연장·갤러리는 민간 행사(사유 공간)로 둔다.
_PUBLIC_PLACE = re.compile(r"국립|시립|구립|군립|도립|공립|문화회관|문화예술회관|문예회관|박물관|도서관|세종문화회관|예술의전당")


def _items(xml_text: str) -> tuple[list[dict], int]:
    root = ET.fromstring(xml_text)
    code = root.findtext("header/resultCode")
    if code != "00":
        raise RuntimeError(f"문화포털: 응답 코드 {code} {root.findtext('header/resultMsg') or root.findtext('.//returnAuthMsg') or ''}")
    rows = [{c.tag: (c.text or "").strip() for c in item} for item in root.iter("item")]
    return rows, int(root.findtext("body/totalCount") or len(rows))


def region_of(row: dict) -> str | None:
    head = AREA_HEAD.get(row.get("area", ""))
    rid = regions.of_org(f"{head} {row.get('sigungu', '')}") if head else None
    return rid if rid and "-" in rid else None


def fetch_new(fetcher: Fetcher, known: set[str], today: date | None = None) -> list[dict]:
    """수도권의 진행·예정 공연·전시 가운데 처음 보는 것만, 상세를 붙여 돌려준다."""
    key = unquote(config.require("DATA_GO_KR_KEY"))
    today = today or config.today_kst()
    span = {"from": f"{today:%Y%m%d}", "to": f"{today + timedelta(days=DAYS_AHEAD):%Y%m%d}"}
    rows, page, total = [], 1, None
    while total is None or (page - 1) * PAGE < total:
        resp = fetcher.get(f"{BASE}/period2", {"PageNo": page, "numOfrows": PAGE, **span, "serviceKey": key}, kind="api")
        got, total = _items(resp.text)
        if not got:
            break
        rows += got
        page += 1
    local = [r for r in rows if region_of(r) and r.get("seq")]
    # 이미 넣은 글의 기간이 바뀌었는지 볼 수 있게 목록의 날짜를 남긴다 (collect_apis 가 store.sync_dates 로 반영).
    fetch_new.listed = {r["seq"]: (_ymd(r.get("startDate")), _ymd(r.get("endDate"))) for r in local}
    fresh = [r for r in local if r["seq"] not in known]
    fresh.sort(key=lambda r: region_of(r).startswith("seoul-"))    # 자료가 적은 경기·인천부터 받는다
    print(f"    문화포털: 전국 {len(rows)}건 중 수도권의 처음 보는 글 {len(fresh)}건 (이번에 상세 {min(len(fresh), MAX_DETAILS)}건)")
    out = []
    for r in fresh[:MAX_DETAILS]:
        resp = fetcher.get(f"{BASE}/detail2", {"seq": r["seq"], "serviceKey": key}, kind="api")
        detail, _ = _items(resp.text)
        out.append({**r, **(detail[0] if detail else {})})
    return out


def _ymd(value) -> date | None:
    text = str(value or "")
    try:
        return date(int(text[:4]), int(text[4:6]), int(text[6:8])) if len(text) == 8 else None
    except ValueError:
        return None


def normalize(row: dict, *, today: date) -> dict | None:
    region_id = region_of(row)
    start, end = _ymd(row.get("startDate")), _ymd(row.get("endDate"))
    # 제목의 기호가 두 번 바뀌어 온다(&amp;lt;). 꼬리표 지우기를 쓰면 <작품 이름> 이 지워지므로 기호만 되돌린다.
    title = " ".join(html.unescape(html.unescape(row.get("title") or "")).split()) or None
    link = n.clean(row.get("url")) or n.clean(row.get("placeUrl"))
    external_id = n.clean(row.get("seq"))
    if not region_id or not title or not external_id or not start or not end or start > end or end < today:
        return None
    if not link or not link.startswith("http"):
        return None
    place = n.clean(row.get("place"))
    draft = {
        "region_id": region_id,
        "source_id": SOURCE_ID,
        "external_id": external_id,
        "category": "public_event" if _PUBLIC_PLACE.search(place or "") else "private_private_space",
        "subtype": n.clean(row.get("realmName")) or n.clean(row.get("serviceName")),
        "title": title,
        "start_date": start,
        "end_date": end,
        "time_text": None,
        "place_text": place or n.clean(row.get("placeAddr")),
        "organizer": None,
        "target_text": None,
        "cost_text": n.clean(row.get("price")),
        "apply_start": None,
        "apply_end": None,
        "apply_method": None,
        "contact": n.org_phone(row.get("phone")),
        "verify_level": "confirmed",          # 문화체육관광부 산하 기관이 공공 API 로 내는 등록 정보
        "poster_status": "link_only" if n.clean(row.get("imgUrl")) else "missing",
        "poster_source": n.clean(row.get("imgUrl")),
        "interests": ["문화"],
        "target_ages": [],
        "_link": link,
        "_place": n.place_draft(region_id, place, row.get("gpsY"), row.get("gpsX"), "public_data"),
        "_details": n.detail_lines([("content", row.get("contents1"))]),
        "_raw": row,
    }
    return n.finish(draft, today=today)


def row_id(row: dict) -> str | None:
    return row.get("seq")


def prepare(drafts: list[dict], places: list[dict], items: list[dict]) -> list[dict]:
    return n.drop_known(drafts, items, SOURCE_ID)
