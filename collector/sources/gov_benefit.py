"""대한민국 공공서비스(혜택) 정보 (공공데이터포털 15113968, serviceList).

서울의 자치구·서울시·전국 대상 사업을 구분해 넣는다. 구분은 항목의 region_id 에 담는다.
  seoul-<자치구>  소관기관이 서울의 그 자치구 (예: seoul-jongno)
  seoul         소관기관이 서울시 본청·교육청·시 산하기관
  kr            중앙행정기관·공공기관
다른 시·도의 사업은 넣지 않는다.

자격을 판정하지 않는다. 대상 요건은 요약하지 않고 원문 문장을 그대로 싣는다.
"""

from __future__ import annotations

import re
from datetime import date

from collector.common import regions
from collector.common.http import Fetcher
from collector.sources import _normalize as n
from collector.sources._fetch import odcloud_rows

SOURCE_ID = "api-gov-benefit"
URL = "https://api.odcloud.kr/api/gov24/v3/serviceList"

NATIONAL_TYPES = {"중앙행정기관", "공공기관"}

INTEREST_BY_FIELD = {
    "보육·교육": ["육아", "교육"],
    "임신·출산": ["육아"],
    "보건·의료": ["건강"],
    "고용·창업": ["일자리"],
    "문화·환경": ["문화"],
}


def fetch(fetcher: Fetcher) -> list[dict]:
    return odcloud_rows(fetcher, URL)


def scope(row: dict) -> str | None:
    org = (row.get("소관기관명") or "").strip()
    kind = (row.get("소관기관유형") or "").strip()
    if "종로구" in org:
        return regions.PILOT
    gu = regions.seoul_gu_in(org)              # '서울특별시 강남구', '서울특별시금천구시설관리공단'
    if gu:
        return gu
    if kind in NATIONAL_TYPES:
        return "kr"
    if org.startswith(("서울", "(재)서울")):
        return "seoul"
    return None


def normalize(row: dict, *, today: date) -> dict | None:
    region_id = scope(row)
    title, link = n.clean(row.get("서비스명")), n.clean(row.get("상세조회URL"))
    external_id = n.clean(row.get("서비스ID"))
    if not region_id or not title or not link or not external_id:
        return None

    deadline_text = n.clean(row.get("신청기한"))
    # 기간이 정해진 사업만 마감일을 읽는다. 연도가 없는 표기는 추정하지 않는다.
    apply_end = n.last_date(deadline_text) if row.get("신청기한유형") == "기간설정" else None

    org, dept = n.clean(row.get("소관기관명")), n.clean(row.get("부서명"))
    target = "\n".join(t for t in (n.clean(row.get("지원대상")), n.clean(row.get("선정기준"))) if t)

    draft = {
        "region_id": region_id,
        "source_id": SOURCE_ID,
        "external_id": external_id,
        "category": "benefit",
        "subtype": n.clean(row.get("서비스분야")),
        "title": title,
        "start_date": None,
        "end_date": None,
        "time_text": deadline_text,            # 신청기한의 원문 표기
        "place_text": n.clean(row.get("접수기관")),
        "organizer": " ".join(t for t in (org, dept) if t) or None,
        "target_text": target or None,
        "cost_text": n.clean(row.get("지원유형")),
        "apply_start": None,
        "apply_end": apply_end,
        "apply_method": n.clean(row.get("신청방법")),
        "contact": n.org_phone(row.get("전화문의")),
        "verify_level": "confirmed",
        "poster_status": "missing",
        "poster_source": None,
        "interests": INTEREST_BY_FIELD.get((row.get("서비스분야") or "").strip(), []),
        "target_ages": [],
        "_link": link,
        "_place": None,                        # 혜택은 지도에 찍지 않는다
        "_details": n.detail_lines([("intent", row.get("서비스목적요약")),
                                    ("content", row.get("지원내용"))]),
        "_raw": row,
    }
    draft = n.finish(draft, today=today)
    draft["unknown_fields"] = [f for f in draft["unknown_fields"] if f != "place_text"]
    return draft
