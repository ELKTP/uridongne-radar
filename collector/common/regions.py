"""서비스 지역. 시범 지역은 종로구이고, 서울의 다른 자치구는 공공 API 층부터 연다 (2026-12-03 결정).

지역 id 는 item.region_id, place.region_id, 화면의 지역 선택에 함께 쓰인다.
"""

from __future__ import annotations

PILOT = "seoul-jongno"

SEOUL_GU = {
    "종로구": "seoul-jongno", "중구": "seoul-jung", "용산구": "seoul-yongsan", "성동구": "seoul-seongdong",
    "광진구": "seoul-gwangjin", "동대문구": "seoul-dongdaemun", "중랑구": "seoul-jungnang",
    "성북구": "seoul-seongbuk", "강북구": "seoul-gangbuk", "도봉구": "seoul-dobong", "노원구": "seoul-nowon",
    "은평구": "seoul-eunpyeong", "서대문구": "seoul-seodaemun", "마포구": "seoul-mapo",
    "양천구": "seoul-yangcheon", "강서구": "seoul-gangseo", "구로구": "seoul-guro", "금천구": "seoul-geumcheon",
    "영등포구": "seoul-yeongdeungpo", "동작구": "seoul-dongjak", "관악구": "seoul-gwanak",
    "서초구": "seoul-seocho", "강남구": "seoul-gangnam", "송파구": "seoul-songpa", "강동구": "seoul-gangdong",
}
# 긴 이름부터 본다: '동대문구' 를 '중구'·'대문구' 같은 짧은 이름보다 먼저.
_BY_LENGTH = sorted(SEOUL_GU, key=len, reverse=True)


def seoul_gu(name: str | None) -> str | None:
    """API 의 자치구 칸('마포구') → 지역 id."""
    return SEOUL_GU.get((name or "").strip())


def seoul_gu_in(org: str | None) -> str | None:
    """기관 이름에 든 서울 자치구 → 지역 id. '서울'로 시작하는 기관만 본다(부산 중구·강서구와 섞이지 않게)."""
    org = (org or "").strip()
    if not org.startswith(("서울", "(재)서울")):
        return None
    return next((SEOUL_GU[gu] for gu in _BY_LENGTH if gu in org), None)


def rows() -> list[dict]:
    """region 표에 넣을 행. 시범 지역 밖의 자치구는 '구축 중'(공공 API 정보만)으로 연다."""
    return [{"id": rid, "name": f"서울 {gu}", "status": "pilot" if rid == PILOT else "building"}
            for gu, rid in SEOUL_GU.items()]
