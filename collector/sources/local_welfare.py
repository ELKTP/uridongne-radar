"""한국사회보장정보원 지자체복지서비스 (공공데이터포털 15108347, B554287/LocalGovernmentWelfareInformations).

실제 응답으로 확인한 것 (2026-12-08, tests/fixtures/api/local-welfare.*.xml)
- LcgvWelfarelist?serviceKey=&pageNo=&numOfRows= : XML. 전국 약 4,800건이 한 목록에 있다.
  칸: servId, servNm, servDgst(한 줄 소개), ctpvNm(시·도), sggNm(시군구, 없으면 시·도 사업), bizChrDeptNm(담당 부서),
      aplyMtdNm(신청 방법), sprtCycNm(지원 주기), srvPvsnNm(제공 유형), lifeNmArray, intrsThemaNmArray, servDtlLink(복지로 안내 화면)
- 지역 조건(ctpvNm·sggNm)을 붙인 호출은 응답이 오지 않아(시간 초과) 쓰지 않는다. 전부 받아 수도권만 남긴다.
- 상세(LcgvWelfaredetailed)는 글마다 한 번씩 불러야 해 부르지 않는다. 대상 요건은 복지로 안내 화면에서 보게 한다.

자격을 판정하지 않는다. 정부24 혜택(api-gov-benefit)에 같은 지역·같은 이름이 있으면 넣지 않는다.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import date
from urllib.parse import unquote

from collector.common import config, regions
from collector.common.http import Fetcher
from collector.sources import _normalize as n

SOURCE_ID = "api-local-welfare"
URL = "https://apis.data.go.kr/B554287/LocalGovernmentWelfareInformations/LcgvWelfarelist"
PAGE = 100          # 2026-12-12 확인: 500을 청해도 한 쪽에 100건만 준다. 100으로 청해야 쪽 번호가 어긋나지 않는다.
METRO = ("서울특별시", "경기도", "인천광역시")
INTEREST_BY_THEME = {"일자리": "일자리", "교육": "교육", "보육": "육아", "임신·출산": "육아", "입양·위탁": "육아",
                     "신체건강": "건강", "정신건강": "건강", "문화·여가": "문화"}


def fetch(fetcher: Fetcher) -> list[dict]:
    key = unquote(config.require("DATA_GO_KR_KEY"))
    rows, page, total = [], 1, None
    while total is None or len(rows) < total:      # 받은 건수로 센다 (한 쪽 건수가 청한 것보다 적을 수 있다)
        root = ET.fromstring(fetcher.get(URL, {"serviceKey": key, "pageNo": page, "numOfRows": PAGE}, kind="api").text)
        if root.findtext("resultCode") != "0":
            raise RuntimeError(f"지자체복지: 예상과 다른 응답 {root.findtext('resultCode')} {root.findtext('resultMessage')}")
        total = int(root.findtext("totalCount") or 0)
        got = [{c.tag: (c.text or "") for c in item} for item in root.findall("servList")]
        if not got:
            break
        rows += got
        page += 1
    metro = [r for r in rows if r.get("ctpvNm") in METRO]
    print(f"    지자체복지: 전국 {len(rows)}건 중 수도권 {len(metro)}건")
    return metro


def region_of(row: dict) -> str | None:
    return regions.of_org(" ".join(t for t in (row.get("ctpvNm"), row.get("sggNm")) if t))


def normalize(row: dict, *, today: date) -> dict | None:
    region_id = region_of(row)
    title, link, external_id = n.clean(row.get("servNm")), n.clean(row.get("servDtlLink")), n.clean(row.get("servId"))
    if not region_id or not title or not link or not external_id:
        return None
    themes = [t.strip() for t in (row.get("intrsThemaNmArray") or "").split(",") if t.strip()]
    who = ", ".join(t for t in (n.clean(row.get("lifeNmArray")), n.clean(row.get("trgterIndvdlNmArray"))) if t)
    draft = {
        "region_id": region_id,
        "source_id": SOURCE_ID,
        "external_id": external_id,
        "category": "benefit",
        "subtype": themes[0] if themes else "복지",
        "title": title,
        "start_date": None,
        "end_date": None,
        "time_text": None,
        "place_text": None,
        "organizer": n.clean(row.get("bizChrDeptNm")),
        "target_text": who or None,             # 생애주기·대상 구분만. 자세한 요건은 원문에서 본다
        "cost_text": n.clean(row.get("srvPvsnNm")),
        "apply_start": None,
        "apply_end": None,
        "apply_method": n.clean(row.get("aplyMtdNm")),
        "contact": None,
        "verify_level": "confirmed",            # 지자체가 복지로에 등록한 정보
        "poster_status": "missing",
        "poster_source": None,
        "interests": sorted({INTEREST_BY_THEME[t] for t in themes if t in INTEREST_BY_THEME}),
        "target_ages": [],
        "_link": link,
        "_place": None,                         # 혜택은 지도에 찍지 않는다
        "_details": n.detail_lines([("intent", row.get("servDgst"))]),
        "_raw": row,
    }
    draft = n.finish(draft, today=today)
    draft["unknown_fields"] = [f for f in draft["unknown_fields"] if f not in ("place_text", "time_text", "contact")]
    return draft


def prepare(drafts: list[dict], places: list[dict], items: list[dict]) -> list[dict]:
    from collector.pipeline import candidates as cd

    known: dict[str, list[str]] = {}
    for i in items:
        if i["source_id"] != SOURCE_ID:
            known.setdefault(i["region_id"], []).append(i["title"])
    return [d for d in drafts if not any(cd.same_name(t, d["title"]) for t in known.get(d["region_id"], []))]
