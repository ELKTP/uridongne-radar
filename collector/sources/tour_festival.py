"""한국관광공사 국문 관광정보 서비스의 행사 정보 (공공데이터포털 B551011/KorService2).

실제 응답으로 확인한 것 (2026-12-05)
- searchFestival2: eventStartDate 이후에 시작한 행사를 준다(그 전에 시작해 진행 중인 행사는 빠진다).
  그래서 180일 전부터 받아 끝나지 않은 것만 남긴다. lDongRegnCd 는 시·도(11 서울, 28 인천, 41 경기).
  칸: contentid, title, addr1, addr2, eventstartdate, eventenddate, mapx(경도), mapy(위도), tel, firstimage
- detailCommon2?contentId=: homepage(주최 측 누리집), overview(소개)
- detailIntro2?contentId=&contentTypeId=15: sponsor1(주최), playtime, eventplace, usetimefestival(이용 요금), program
- 예전 주소(KorService1)는 폐기됐다.

목록에는 원문 주소가 없어 상세 2종을 불러야 한다. 처음 보는 행사만 부른다(한 번 실행에 MAX_DETAILS 건까지).
주최 측 누리집 주소가 없는 행사는 원문 링크를 달 수 없어 넣지 않는다.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from urllib.parse import unquote

from collector.common import config, regions
from collector.common.http import Fetcher
from collector.sources import _normalize as n

SOURCE_ID = "api-tourapi"
BASE = "https://apis.data.go.kr/B551011/KorService2"
SIDO = ("11", "28", "41")                      # 서울, 인천, 경기
PAGE, MAX_DETAILS, DAYS_BACK = 100, 150, 180
_URL = re.compile(r"https?://[^\s\"'<>]+")
# 주최가 공공기관으로 보이는 이름. 아니면 민간 행사(공공 공간)로 둔다.
_PUBLIC_ORG = re.compile(r"특별시|광역시|[가-힣]+(시|군|구)청|[가-힣]{2,}(시|군|구)$|경기도|문화재단|관광공사|공사$|공단|진흥원|문화원|박물관|국립|위원회")


def _common(key: str) -> dict:
    return {"serviceKey": key, "MobileOS": "ETC", "MobileApp": "uridongne-radar", "_type": "json"}


def _rows(data: dict) -> tuple[list[dict], int]:
    body = (data.get("response") or {}).get("body") or {}
    if (data.get("response") or {}).get("header", {}).get("resultCode") != "0000":
        raise RuntimeError(f"TourAPI: 예상과 다른 응답 {str(data)[:120]}")
    items = body.get("items") or {}
    rows = items.get("item") or [] if isinstance(items, dict) else []
    return rows, int(body.get("totalCount") or 0)


def region_of(row: dict) -> str | None:
    rid = regions.of_org(" ".join((row.get("addr1") or "").split()[:2]))
    return rid if rid and "-" in rid else None


def fetch_new(fetcher: Fetcher, known: set[str], today: date | None = None) -> list[dict]:
    """수도권의 끝나지 않은 행사 가운데 처음 보는 것만, 상세를 붙여 돌려준다."""
    key = unquote(config.require("DATA_GO_KR_KEY"))
    today = today or config.today_kst()
    rows = []
    for sido in SIDO:
        page, total = 1, None
        while total is None or (page - 1) * PAGE < total:
            data = fetcher.get(f"{BASE}/searchFestival2", {
                **_common(key), "eventStartDate": f"{today - timedelta(days=DAYS_BACK):%Y%m%d}",
                "lDongRegnCd": sido, "numOfRows": PAGE, "pageNo": page, "arrange": "A"}, kind="api").json()
            got, total = _rows(data)
            if not got:
                break
            rows += got
            page += 1
    live = [r for r in rows if (r.get("eventenddate") or "") >= f"{today:%Y%m%d}" and region_of(r)]
    fetch_new.listed = {r["contentid"]: (_ymd(r.get("eventstartdate")), _ymd(r.get("eventenddate")))
                        for r in live if r.get("contentid")}
    fresh = [r for r in live if r.get("contentid") and r["contentid"] not in known]
    print(f"    TourAPI: 수도권 {len(rows)}건 중 끝나지 않은 것 {len(live)}건, 처음 보는 것 {len(fresh)}건 "
          f"(이번에 상세 {min(len(fresh), MAX_DETAILS)}건)")
    out = []
    for r in fresh[:MAX_DETAILS]:
        common, _ = _rows(fetcher.get(f"{BASE}/detailCommon2", {**_common(key), "contentId": r["contentid"]}, kind="api").json())
        intro, _ = _rows(fetcher.get(f"{BASE}/detailIntro2", {**_common(key), "contentId": r["contentid"],
                                                              "contentTypeId": "15"}, kind="api").json())
        out.append({**r, **(common[0] if common else {}), **(intro[0] if intro else {})})
    return out


def _ymd(value) -> date | None:
    text = str(value or "")
    try:
        return date(int(text[:4]), int(text[4:6]), int(text[6:8])) if len(text) == 8 else None
    except ValueError:
        return None


def normalize(row: dict, *, today: date) -> dict | None:
    region_id = region_of(row)
    start, end = _ymd(row.get("eventstartdate")), _ymd(row.get("eventenddate"))
    title, external_id = n.clean(row.get("title")), n.clean(row.get("contentid"))
    link = n.usable_link(*_URL.findall(row.get("homepage") or ""), *_URL.findall(row.get("eventhomepage") or ""))
    if not region_id or not title or not external_id or not start or not end or start > end or end < today or not link:
        return None
    organizer = n.clean(row.get("sponsor1"))
    place = n.clean(row.get("eventplace")) or n.clean(row.get("addr1"))
    draft = {
        "region_id": region_id,
        "source_id": SOURCE_ID,
        "external_id": external_id,
        "category": "public_event" if _PUBLIC_ORG.search(organizer or "") else "private_public_space",
        "subtype": "축제·행사",
        "title": title,
        "start_date": start,
        "end_date": end,
        "time_text": n.clean(row.get("playtime")),
        "place_text": place,
        "organizer": organizer,
        "target_text": n.clean(row.get("agelimit")),
        "cost_text": n.clean(row.get("usetimefestival")),
        "apply_start": None,
        "apply_end": None,
        "apply_method": None,
        "contact": n.org_phone(row.get("sponsor1tel") or row.get("tel")),
        "verify_level": "confirmed",          # 한국관광공사가 공공 API 로 내는 등록 정보
        "poster_status": "link_only" if n.clean(row.get("firstimage")) else "missing",
        "poster_source": n.clean(row.get("firstimage")),
        "interests": ["문화"],
        "target_ages": [],
        "_link": link,
        "_place": n.place_draft(region_id, place, row.get("mapy"), row.get("mapx"), "public_data"),
        "_details": n.detail_lines([("content", row.get("overview")), ("content", row.get("program"))]),
        "_raw": row,
    }
    return n.finish(draft, today=today)


def row_id(row: dict) -> str | None:
    return row.get("contentid")


def prepare(drafts: list[dict], places: list[dict], items: list[dict]) -> list[dict]:
    return n.drop_known(drafts, items, SOURCE_ID)
