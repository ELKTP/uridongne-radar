"""서비스 지역. 목표 범위는 수도권(서울·경기·인천)이다 (2026-12-03 결정).

지역 id 는 item.region_id, place.region_id, 화면의 지역 선택에 함께 쓰인다.
  pilot     시범 지역(종로구). 모든 기능
  building  서울의 다른 자치구. 공공 API 의 행사와 혜택
  waiting   경기·인천의 시군구. 혜택만 (행사 API 를 아직 붙이지 못함)
  running   대표 장소 탐색과 공식 채널 확인을 시작한 지역 (data/seed/regions/<지역 id>.yaml 이 있는 곳)
광역 단위(seoul, gyeonggi, incheon)와 전국(kr)은 혜택의 범위 구분에 쓴다.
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
# 혜택 API 의 소관기관명에 실제로 나오는 이름 (2026-12-03 확인). 인천은 2026-07 개편 뒤의 구 이름이다.
GYEONGGI = {
    "수원시": "suwon", "성남시": "seongnam", "고양시": "goyang", "용인시": "yongin", "부천시": "bucheon",
    "안산시": "ansan", "안양시": "anyang", "남양주시": "namyangju", "화성시": "hwaseong", "평택시": "pyeongtaek",
    "의정부시": "uijeongbu", "시흥시": "siheung", "파주시": "paju", "광명시": "gwangmyeong", "김포시": "gimpo",
    "군포시": "gunpo", "광주시": "gwangju", "이천시": "icheon", "양주시": "yangju", "오산시": "osan",
    "구리시": "guri", "안성시": "anseong", "포천시": "pocheon", "의왕시": "uiwang", "하남시": "hanam",
    "여주시": "yeoju", "양평군": "yangpyeong", "동두천시": "dongducheon", "과천시": "gwacheon",
    "가평군": "gapyeong", "연천군": "yeoncheon",
}
INCHEON = {
    "강화군": "ganghwa", "검단구": "geomdan", "계양구": "gyeyang", "남동구": "namdong", "미추홀구": "michuhol",
    "부평구": "bupyeong", "서해구": "seohae", "연수구": "yeonsu", "영종구": "yeongjong", "옹진군": "ongjin",
    "제물포구": "jemulpo",
}
PROVINCES = {"seoul": "서울특별시", "gyeonggi": "경기도", "incheon": "인천광역시"}
# (기관 이름의 앞머리, 광역 id, 그 안의 시군구 표, 화면에 쓸 앞 이름)
_AREAS = (
    (("서울", "(재)서울"), "seoul", {gu: rid.removeprefix("seoul-") for gu, rid in SEOUL_GU.items()}, "서울"),
    (("경기도",), "gyeonggi", GYEONGGI, "경기"),
    (("인천",), "incheon", INCHEON, "인천"),
)


def _longest_first(table: dict) -> list[str]:
    # '남양주시' 를 '양주시' 보다, '동대문구' 를 '중구' 보다 먼저 본다.
    return sorted(table, key=len, reverse=True)


def seoul_gu(name: str | None) -> str | None:
    """API 의 자치구 칸('마포구') → 지역 id."""
    return SEOUL_GU.get((name or "").strip())


def of_org(org: str | None) -> str | None:
    """기관 이름 → 지역 id. 시군구가 들어 있으면 그 시군구, 없으면 광역. 수도권 밖이면 None.

    '서울특별시 강남구' → seoul-gangnam, '경기도 남양주시' → gyeonggi-namyangju, '경기도교육청' → gyeonggi.
    기관 이름의 앞머리로 광역을 먼저 정하므로 부산 중구·강서구와 섞이지 않는다.
    """
    org = (org or "").strip()
    for heads, province, table, _ in _AREAS:
        if org.startswith(heads):
            local = next((table[name] for name in _longest_first(table) if name in org), None)
            return f"{province}-{local}" if local else province
    return None


def province_of(region_id: str) -> str | None:
    head = region_id.split("-")[0]
    return head if head in PROVINCES else None


def rows() -> list[dict]:
    """region 표에 넣을 시군구 행."""
    out = []
    for _, province, table, label in _AREAS:
        for name, local in table.items():
            rid = f"{province}-{local}"
            status = "pilot" if rid == PILOT else "building" if province == "seoul" else "waiting"
            out.append({"id": rid, "name": f"{label} {name}", "status": status})
    return out


def province_rows() -> list[dict]:
    return [{"id": rid, "name": name, "status": "running"} for rid, name in PROVINCES.items()]
