"""공공 API 수집기 시험. 저장해 둔 표본(tests/fixtures/api)으로만 시험한다. 실제 요청 없음."""

import json
from datetime import date
from pathlib import Path

from collector.sources import _normalize as n
from collector.sources import gov_benefit, seoul_culture, seoul_reservation

FIX = Path(__file__).parent / "fixtures" / "api"
TODAY = date(2026, 11, 30)


def rows(name, service=None):
    data = json.loads((FIX / name).read_text(encoding="utf-8"))
    return data[service]["row"] if service else data["data"]


def test_문화행사_종로구만_항목이_되고_좌표는_위도_경도_순서가_맞다():
    rs = rows("seoul-culture-event.culturalEventInfo.json", "culturalEventInfo")
    drafts = [d for d in (seoul_culture.normalize(r, today=TODAY) for r in rs) if d]
    jongno = [d for d in drafts if d["region_id"] == "seoul-jongno"]
    assert jongno and len(jongno) == sum(1 for r in rs if r["GUNAME"] == "종로구")
    assert all(d["region_id"].startswith("seoul-") for d in drafts)
    d = jongno[0]
    assert d["verify_level"] == "confirmed"
    assert d["start_date"] <= d["end_date"]
    assert d["_link"].startswith("http")
    assert d["external_id"].isdigit()
    if d["_place"]:
        assert 37 < d["_place"]["lat"] < 38 and 126 < d["_place"]["lng"] < 128


def test_문화행사_다른_구와_조사_기간_이전은_넣지_않는다():
    r = dict(rows("seoul-culture-event.culturalEventInfo.json", "culturalEventInfo")[0])
    r.update(GUNAME="강남구", STRTDATE="2026-11-01 00:00:00.0", END_DATE="2026-12-31 00:00:00.0")
    d = seoul_culture.normalize(r, today=TODAY)
    assert d["region_id"] == "seoul-gangnam" and (d["_place"] is None or d["_place"]["region_id"] == "seoul-gangnam")
    r.update(END_DATE="2026-11-15 00:00:00.0")          # 시범 지역 밖은 지난 행사를 넣지 않는다
    assert seoul_culture.normalize(r, today=TODAY) is None
    r["GUNAME"] = "수원시"
    assert seoul_culture.normalize(r, today=TODAY) is None
    r.update(GUNAME="종로구", STRTDATE="2025-01-01 00:00:00.0", END_DATE="2025-06-30 00:00:00.0")
    assert seoul_culture.normalize(r, today=TODAY) is None


def test_문화행사_종료일이_지나면_만료():
    r = dict(rows("seoul-culture-event.culturalEventInfo.json", "culturalEventInfo")[0])
    r.update(GUNAME="종로구", STRTDATE="2025-08-01 00:00:00.0", END_DATE="2025-08-02 00:00:00.0")
    assert seoul_culture.normalize(r, today=TODAY)["state"] == "expired"
    r.update(END_DATE="2026-11-30 00:00:00.0")
    assert seoul_culture.normalize(r, today=TODAY)["state"] == "active"


def test_공공서비스예약_행사만_넣고_대관과_체육시설은_넣지_않는다():
    rs = rows("seoul-reservation.tvYeyakCOllect.json", "tvYeyakCOllect")
    r = dict(next(x for x in rs if x["AREANM"] == "종로구" and x["DIV"] == "문화행사"))
    d = seoul_reservation.normalize(r, today=TODAY)
    assert d and d["external_id"] == r["SVCID"]
    assert d["_place"] is None or 37 < d["_place"]["lat"] < 38
    for div in ("시설대관", "체육시설"):
        r["DIV"] = div
        assert seoul_reservation.normalize(r, today=TODAY) is None


def test_혜택_범위_구분():
    assert gov_benefit.scope({"소관기관명": "서울특별시 종로구", "소관기관유형": "시군구"}) == "seoul-jongno"
    assert gov_benefit.scope({"소관기관명": "서울특별시", "소관기관유형": "광역시도"}) == "seoul"
    assert gov_benefit.scope({"소관기관명": "서울시설공단", "소관기관유형": "지방공기업"}) == "seoul"
    assert gov_benefit.scope({"소관기관명": "국세청", "소관기관유형": "중앙행정기관"}) == "kr"
    assert gov_benefit.scope({"소관기관명": "서울특별시 강남구", "소관기관유형": "시군구"}) == "seoul-gangnam"
    assert gov_benefit.scope({"소관기관명": "서울특별시금천구시설관리공단", "소관기관유형": "지방공기업"}) == "seoul-geumcheon"
    assert gov_benefit.scope({"소관기관명": "서울특별시 동대문구", "소관기관유형": "시군구"}) == "seoul-dongdaemun"
    assert gov_benefit.scope({"소관기관명": "부산광역시 중구", "소관기관유형": "시군구"}) is None
    assert gov_benefit.scope({"소관기관명": "부산광역시", "소관기관유형": "광역시도"}) is None
    assert gov_benefit.scope({"소관기관명": "경기도 남양주시", "소관기관유형": "시군구"}) == "gyeonggi-namyangju"
    assert gov_benefit.scope({"소관기관명": "경기도 양주시", "소관기관유형": "시군구"}) == "gyeonggi-yangju"
    assert gov_benefit.scope({"소관기관명": "경기도교육청", "소관기관유형": "교육청"}) == "gyeonggi"
    assert gov_benefit.scope({"소관기관명": "인천광역시부평구시설관리공단", "소관기관유형": "지방공기업"}) == "incheon-bupyeong"
    assert gov_benefit.scope({"소관기관명": "인천광역시", "소관기관유형": "광역시도"}) == "incheon"


def test_혜택_대상_요건은_원문_그대로이고_연도_없는_마감일은_추정하지_않는다():
    r = rows("gov-benefit.serviceList.json")[0]
    d = gov_benefit.normalize(r, today=TODAY)
    assert d["category"] == "benefit" and d["_place"] is None
    assert n.clean(r["지원대상"]) in d["target_text"]
    assert d["apply_end"] is None            # '5.1.~5.31.' 처럼 연도가 없는 표기
    assert d["time_text"] == n.clean(r["신청기한"])


def test_세종문화회관_공연():
    from collector.sources import sejong_perform as sp
    assert sp.venue("세종체임버홀") == ("seoul-jongno", "세종문화회관 세종체임버홀")
    assert sp.venue("꿈의숲 콘서트홀") == ("seoul-gangbuk", "꿈의숲아트센터 콘서트홀")
    assert sp.venue("어느 다른 곳") is None
    assert sp.seats("{SEAT_PRICE=KRW 70,000, PERFORM_IDX=1, SEAT_RATING=R}, {SEAT_PRICE=KRW 50,000, PERFORM_IDX=1, SEAT_RATING=S}") \
        == "R KRW 70,000 / S KRW 50,000"
    row = {"PERFORM_IDX": "37811", "GENRE_NAME": "클래식", "TITLE": "겨울 음악회", "START_DATE": "20261216",
           "END_DATE": "20261216", "PLACE_LIST": "세종체임버홀", "LIMIT_AGE": "7", "INQUIRY_PHONE": "02-399-1000",
           "PLAY_TIME": "{DATE=2026-12-16, NAME=, TIME=17:00, PERFORM_IDX=37811}", "SEAT_INFO": "",
           "INFO_URL": "https://www.sejongpac.or.kr/x", "FILE_URL": "", "SYNOPSIS": "<p>현악 사중주</p>"}
    d = sp.normalize(row, today=TODAY)
    assert d["region_id"] == "seoul-jongno" and d["time_text"] == "17:00" and d["start_date"] == date(2026, 12, 16)
    assert d["target_text"] == "관람 연령: 7세 이상" and d["_details"][0]["sentence"] == "현악 사중주"
    assert sp.normalize({**row, "END_DATE": "20261101", "START_DATE": "20261101"}, today=TODAY) is None   # 지난 공연
    place = {"id": "p1", "region_id": "seoul-jongno", "name": "세종문화회관 세종체임버홀", "lat": 37.57, "lng": 126.97,
             "coord_source": "seoul_api"}
    other = {"region_id": "seoul-jongno", "source_id": "api-seoul-culture-event", "title": "[세종문화회관] 겨울 음악회",
             "start_date": "2026-12-16", "end_date": "2026-12-16"}
    assert sp.prepare([dict(d)], [place], [])[0]["_place"]["id"] == "p1"
    assert sp.prepare([dict(d)], [place], [other]) == []                # 다른 출처에 이미 있는 공연


def test_도구():
    assert n.parse_date("2026-12-01 00:00:00.0") == date(2026, 12, 1)
    assert n.parse_date("12월 1일") is None
    assert n.last_date("2026.03.01 ~ 2026.03.31") == date(2026, 3, 31)
    assert n.org_phone("02-123-4567") == "02-123-4567"
    assert n.org_phone("담당 010-1234-5678") is None
    assert n.coords("37.57", "126.98") == (37.57, 126.98)
    assert n.coords("126.98", "37.57") is None      # 위도·경도가 뒤바뀐 값은 받지 않는다
    assert n.coords("", "") is None
    assert n.clean("<p>가&amp;나</p><br/> 다 ") == "가&나\n다"
    assert len(n.detail_lines([("content", "\n".join(f"줄 {i}" for i in range(20)))])) == 7


def test_jongno_library_detail():
    from pathlib import Path
    from collector.sources import jongno_library as lib

    d = Path(__file__).parent / "fixtures" / "jongno-library"
    assert len(lib.list_ids((d / "list1.html").read_text(encoding="utf-8"))) == 30
    x = lib.normalize((d / "detail-6241.html").read_text(encoding="utf-8"), "6241",
                      today=date(2026, 12, 1))
    assert x["title"] == "성인 겨울특강 <국악으로 얼쑤절쑤_겨울, 해금>"
    assert (x["start_date"], x["end_date"]) == (date(2026, 12, 4), date(2026, 12, 18))
    assert (x["apply_start"], x["apply_end"]) == (date(2026, 11, 25), date(2026, 12, 3))
    assert x["place_text"] == "우리소리도서관" and x["time_text"] == "19:00 ~ 21:00 / 금요일"
    assert x["cost_text"] is None and "cost_text" in x["unknown_fields"]   # 본문 값은 지어내지 않는다
    y = lib.normalize((d / "detail-6253.html").read_text(encoding="utf-8"), "6253",
                      today=date(2026, 12, 1))
    assert y["time_text"] == "금요일" and y["contact"] == "02-3672-0234"


def test_문화포털_공연전시():
    from collector.sources import kcisa_culture as kc
    xml = ("<response><header><resultCode>00</resultCode></header><body><totalCount>1</totalCount><items><item>"
           "<seq>393376</seq><title>[대학로] 연극 &amp;amp;lt;오백에 삼십&amp;amp;gt;</title><startDate>20261121</startDate>"
           "<endDate>20261231</endDate><place>JTN아트홀</place><realmName>연극</realmName><area>서울</area>"
           "<sigungu>종로구</sigungu><gpsX>127.0039</gpsX><gpsY>37.5766</gpsY><price>일반석 50,000원</price>"
           "<url>https://example.org/t/1</url><phone>02-743-7679</phone></item></items></body></response>")
    rows, total = kc._items(xml)
    assert total == 1 and kc.region_of(rows[0]) == "seoul-jongno"
    d = kc.normalize(rows[0], today=TODAY)
    assert d["title"] == "[대학로] 연극 <오백에 삼십>" and d["category"] == "private_private_space"
    assert d["_place"]["lat"] == 37.5766 and d["_place"]["coord_source"] == "public_data" and d["_link"] == "https://example.org/t/1"
    assert kc.normalize({**rows[0], "place": "국립극장"}, today=TODAY)["category"] == "public_event"
    assert kc.normalize({**rows[0], "url": ""}, today=TODAY) is None                  # 원문 주소가 없으면 넣지 않는다
    assert kc.region_of({"area": "충북", "sigungu": "청주시"}) is None
    assert kc.region_of({"area": "경기", "sigungu": "수원시"}) == "gyeonggi-suwon"


def test_경기도_문화행사():
    from collector.sources import gg_culture as gg
    row = {"INST_NM": "경기문화재단", "TITLE": "짐 아비뇽 특별전", "CATEGORY_NM": "전시",
           "URL": "https://ggc.ggcf.kr/cultureEvents/view/6aed84898a28bda54c97e344", "EVENT_TM_INFO": "10:00 ~ 18:00",
           "PARTCPT_EXPN_INFO": "성인: 12,000원", "TELNO_INFO": "02-733-2798 (UNC갤러리)",
           "HOST_INST_NM": "성남문화재단, UNC갤러리", "HMPG_URL": "https://example.org/exhibit/1",
           "BEGIN_DE": "20261218", "END_DE": "20270321"}
    d = gg.normalize(row, today=TODAY)
    assert d["region_id"] == "gyeonggi-seongnam" and d["external_id"] == "6aed84898a28bda54c97e344"
    assert d["_link"] == "https://example.org/exhibit/1" and d["category"] == "public_event" and d["place_text"] is None
    assert (d["start_date"], d["end_date"]) == (date(2026, 12, 18), date(2027, 3, 21))
    assert gg.normalize({**row, "HMPG_URL": None}, today=TODAY)["_link"] == row["URL"]   # 원문이 없으면 재단 안내 쪽
    assert gg.region_of({"TITLE": "남양주시 전문가특강", "HOST_INST_NM": None}) == "gyeonggi-namyangju"
    assert gg.region_of({"TITLE": "겨울 음악회", "HOST_INST_NM": "어느 갤러리"}) == "gyeonggi"    # 시군을 모르면 광역
    assert gg.normalize({**row, "END_DE": "20261101"}, today=TODAY) is None


def test_관광공사_축제():
    from collector.sources import tour_festival as tf
    row = {"contentid": "3439947", "title": "겨울 빛 축제", "addr1": "경기도 고양시 일산서구 킨텍스로 217-59",
           "eventstartdate": "20261203", "eventenddate": "20261227", "mapx": "126.7420", "mapy": "37.6646",
           "tel": "02-552-1281", "homepage": '<a href="https://example.org/fest" target="_blank">누리집</a>',
           "sponsor1": "고양시청", "playtime": "12:00 ~ 22:00", "eventplace": "킨텍스 광장", "overview": "빛 조형물 전시"}
    d = tf.normalize(row, today=TODAY)
    assert d["region_id"] == "gyeonggi-goyang" and d["_link"] == "https://example.org/fest"
    assert d["category"] == "public_event" and d["time_text"] == "12:00 ~ 22:00" and d["_place"]["lng"] == 126.742
    assert tf.normalize({**row, "sponsor1": "어느 상인회"}, today=TODAY)["category"] == "private_public_space"
    assert tf.normalize({**row, "homepage": ""}, today=TODAY) is None
    assert tf.normalize({**row, "addr1": "부산광역시 중구 광복로"}, today=TODAY) is None
    assert n.drop_known([d], [{"region_id": "gyeonggi-goyang", "source_id": "x", "title": "2026 겨울 빛 축제",
                               "start_date": "2026-12-01", "end_date": "2026-12-31"}], "api-tourapi") == []


def test_문의처에는_기관_부서와_전화만_남긴다():
    from collector.sources import _normalize as n
    assert n.org_phone("기획팀 홍길동 대리/02-123-4567") == "기획팀 02-123-4567"
    assert n.org_phone("기술보호과 김철수 사무관 044-123-4567") == "기술보호과 044-123-4567"
    assert n.org_phone("기획팀 곽재원 대리/02-123-4567") == "기획팀 02-123-4567"        # 이름이 '원' 으로 끝나도
    assert n.org_phone("기획팀 김정국 주무관 02-123-4567") == "기획팀 02-123-4567"
    assert n.org_phone("홍길동 주무관 02-123-4567") == "02-123-4567"
    assert n.org_phone("김영관/02-123-4567") == "02-123-4567"                          # 직함이 없어도
    assert n.org_phone("협력재단 우민수 사원/02-123-4567") == "협력재단 02-123-4567"
    assert n.org_phone("중장년고용촉진팀 (최민수 책임컨설턴트)/02-123-4567") == "중장년고용촉진팀 02-123-4567"
    assert n.org_phone("문의: 홍길동주무관 02-123-4567") == "02-123-4567"
    assert n.org_phone("한국개발연구원 044-123-4567") == "한국개발연구원 044-123-4567"   # 기관 이름은 둔다
    assert n.org_phone("02-733-2798 (UNC갤러리)") == "02-733-2798"
    assert n.org_phone("다산콜센터 120") == "다산콜센터 120"
    assert n.org_phone("누리집 참고") is None
    assert n.usable_link("https://www.enticket.com:469/a", "https://example.org/b") == "https://example.org/b"


def test_예약_글의_약관과_빈_제목은_상세에서_뺀다():
    text = ("1. 공공시설 예약서비스 이용시 필수 준수사항 모든 서비스의 이용은 담당 기관의 규정에 따릅니다. "
            "2. 시설예약 비회원일 경우에는 서울시 통합 회원에 가입 하시게 되면 혜택을 받으실 수 있습니다. "
            "3. 상세내용 &crarr;<br>4. 주의사항<br>")
    assert seoul_reservation._without_boilerplate(text) is None
    kept = seoul_reservation._without_boilerplate(text.replace("&crarr;", "숲길을 걸으며 정원을 가꿉니다.") + "편한 신발을 신고 오세요.")
    assert kept.splitlines() == ["숲길을 걸으며 정원을 가꿉니다.", "편한 신발을 신고 오세요."]


def test_장소_자리의_안내_문구는_장소로_쓰지_않는다():
    assert n.real_place("본문 장소 참조") is None
    assert n.real_place("추후 공지") is None
    assert n.real_place("서울식물원 마곡문화관") == "서울식물원 마곡문화관"
    assert n.place_draft("seoul-mapo", "본문 장소 참조", 37.55, 126.92, "seoul_api") is None


def test_시간이_양쪽_모두_0시면_값이_없는_것으로_본다():
    assert n.clock_text("00:00", "00:00") is None
    assert n.clock_text("10:00", "18:00") == "10:00~18:00"
    assert n.clock_text("10:00", None) is None


def test_올린_사람이_관리자에게_남긴_부탁은_상세에_싣지_않는다():
    text = "동대문디자인플라자를 걸으며 건축 이야기를 듣습니다." + chr(10) + "기존 건축투어 글은 삭제해주시고, 새로 업로드 부탁드립니다."
    assert [d["sentence"] for d in n.detail_lines([("content", text)])] == ["동대문디자인플라자를 걸으며 건축 이야기를 듣습니다."]


def test_예약_행사의_관심_분야는_소분류로_나눈다():
    assert seoul_reservation.interests_of("문화행사", "서울형키즈카페") == ["육아"]
    assert seoul_reservation.interests_of("문화행사", "산림여가") == ["건강"]
    assert seoul_reservation.interests_of("문화행사", "전시/관람") == ["문화"]
    assert seoul_reservation.interests_of("교육", "역사") == ["교육"]


def test_문화_환경_분야의_혜택은_이름에_문화_낱말이_있을_때만_문화로_본다():
    assert gov_benefit.interests_of("문화·환경", "EM 발효액 무상 보급") == []
    assert gov_benefit.interests_of("문화·환경", "구립 미술관 관람료 감면") == ["문화"]
    assert gov_benefit.interests_of("보건·의료", "예방접종 지원") == ["건강"]


def test_혜택의_지원_유형은_가운뎃점으로_이어_적는다():
    assert gov_benefit.support_text("현금||현물") == "현금·현물"
    assert gov_benefit.support_text("현금") == "현금"
    assert gov_benefit.support_text(None) is None


def test_기관이_기타인_서울시_문화행사는_이름과_장소로_공공_민간을_가른다():
    assert seoul_culture.category_of("종로구", "행사", None) == "public_event"
    assert seoul_culture.category_of("기타", "[국립중앙박물관] 그리스가 로마에게", "상설전시관") == "public_event"
    assert seoul_culture.category_of("기타", "피아노 독주회", "세종문화회관 체임버홀") == "private_public_space"
    assert seoul_culture.category_of("기타", "[대학로] 연극", "소극장") == "private_private_space"


def test_seodaemun_library_list_and_detail():
    from pathlib import Path
    from collector.sources import seodaemun_library as lib

    d = Path(__file__).parent / "fixtures" / "seodaemun-library"
    read = lambda name: (d / name).read_text(encoding="utf-8")
    rows = lib.list_rows(read("event-list.html"), "event")
    assert len(rows) == 10 and rows[0] == ("199820", date(2026, 12, 18))
    old = lib.list_rows(read("event-list-p2.html"), "event")
    assert len(old) == 10 and sum(end >= date(2026, 12, 6) for _, end in old) == 3   # 2쪽에도 오래 여는 행사가 남아 있다
    assert len(lib.list_rows(read("lecture-list.html"), "lecture")) == 4

    x = lib.normalize(read("event-detail-199820.html"), "event", "199820", today=date(2026, 12, 6))
    assert x["title"] == "[도담 개관행사] 몰입독서의 날 '도서관 쉬는 날, 책 읽으러 올 사람?!'"
    assert (x["start_date"], x["end_date"]) == (date(2026, 12, 18), date(2026, 12, 18))
    assert (x["apply_start"], x["apply_end"]) == (date(2026, 11, 30), date(2026, 12, 14))
    assert x["place_text"] == "홍은도담도서관 2층 종합자료실(독서공간) / 3층 다목적실(휴게공간)"
    assert x["time_text"] == "11:00~17:00" and x["target_text"] == "성인 10명" and x["cost_text"] == "무료"
    assert x["contact"] == "02-360-8602" and x["apply_method"] == "서대문구립도서관 누리집에서 접수"
    assert x["external_id"] == "event-199820" and x["state"] == "active" and x["_library"] == "도담"
    assert x["_link"].endswith("eventDetail.do?eventIdx=199820")
    # 담당자 이름은 어디에도 남기지 않는다.
    assert "김미현" not in str(x) and "담당자" not in x["_raw"]["fields"]

    y = lib.normalize(read("lecture-detail-198850.html"), "lecture", "198850", today=date(2026, 12, 6))
    assert y["title"] == "[2026 2기 특강] 경제상식 다지기" and y["cost_text"] == "무료"   # '0원 / 1주'
    assert y["place_text"] == "천연동 자치회관 강의실" and y["time_text"] == "10:00~12:00"
    assert "서규찬" not in str(y["_raw"]["fields"])


def test_seoul_library_list_and_detail():
    from pathlib import Path
    from collector.sources import seoul_library as lib

    d = Path(__file__).parent / "fixtures" / "junggu-seoul-library"
    read = lambda name: (d / name).read_text(encoding="utf-8")
    rows = lib.list_rows(read("lecture-list-cpp20.html"))
    assert len(rows) == 20 and rows[0] == ("7681", date(2026, 12, 9))
    assert rows[14] == ("7402", date(2026, 11, 28))                      # '2026/10/10 ~ 2026/11/28' 은 끝나는 날을 읽는다
    assert sum(end >= date(2026, 12, 6) for _, end in rows) == 4          # 나머지 16건은 끝난 강좌

    x = lib.normalize(read("lecture-detail-7681.html"), "7681", today=date(2026, 12, 6))
    assert x["title"] == "토닥토닥 북콘서트 -(강원석) 수고한 오늘, 빛날 내일"
    assert (x["start_date"], x["end_date"]) == (date(2026, 12, 9), date(2026, 12, 9))
    assert (x["apply_start"], x["apply_end"]) == (date(2026, 12, 3), date(2026, 12, 9))
    assert x["place_text"] == "서울도서관 생각마루" and x["time_text"] == "수요일 18:30 ~ 21:00"
    assert x["target_text"] == "서울도서관 회원" and x["cost_text"] == "무료" and x["contact"] == "02-2133-0238"
    assert x["apply_method"] == "서울도서관 누리집에서 온라인 선착순 접수"
    assert x["external_id"] == "lecture-7681" and x["state"] == "active" and x["region_id"] == "seoul-jung"
    # 포스터는 robots.txt 가 막은 경로(/apload/)에 있어 싣지 않는다.
    assert x["poster_status"] == "missing" and x["poster_source"] is None and "apload" not in str(x)
    assert "​" not in str(x["_details"])


def test_sema_education_and_event():
    from pathlib import Path
    from collector.sources import sema

    d = Path(__file__).parent / "fixtures" / "junggu-sema"
    read = lambda name: (d / name).read_text(encoding="utf-8")
    rows = sema.list_rows(read("whatson-ec.html"))
    assert len(rows) == 12 and rows[1] == ("EP", "1618601") and ("CE", "1583169") in rows
    assert len(sema.list_rows(read("whatson-ec-p2.html"))) == 9 and not set(rows) & set(sema.list_rows(read("whatson-ec-p2.html")))

    x = sema.normalize(read("edu-detail-1618601.html"), "EP", "1618601", today=date(2026, 12, 6))
    assert x["title"] == "아카이브 스터디: 시각성 탐구"                  # 아래쪽 '관련 프로그램'의 제목을 집지 않는다
    assert x["region_id"] == "seoul-jongno" and x["_library"] == "서울시립 미술아카이브"   # 분관이 있는 구로 넣는다
    assert (x["start_date"], x["end_date"]) == (date(2026, 12, 5), date(2026, 12, 17))
    assert (x["apply_start"], x["apply_end"]) == (date(2026, 11, 26), date(2026, 12, 16))
    assert x["place_text"] == "서울시립 미술아카이브 나눔동 2층 다목적홀" and x["time_text"] == "오후 2:00 ~ 오후 4:00"
    assert x["target_text"] == "성인" and x["cost_text"] == "무료" and x["apply_method"] == "서울시립미술관 누리집에서 신청"
    assert x["external_id"] == "ep-1618601" and x["_link"].endswith("education/detail?acadmyEeNo=1618601")

    y = sema.normalize(read("event-detail-1583169.html"), "CE", "1583169", today=date(2026, 12, 6))
    assert y["title"] == "26/27 레퍼런스 라이브러리 ‘책 생각들’" and y["target_text"] == "누구나"
    assert (y["start_date"], y["end_date"]) == (date(2026, 8, 27), date(2027, 6, 20))
    assert y["apply_method"] is None and y["cost_text"] is None       # 화면에 없는 값은 지어내지 않는다

    assert sema.branch_of("서울시립미술관 서소문본관 지하1층 세마홀")[0] == "seoul-jung"
    assert sema.branch_of("서울시립 북서울미술관")[0] == "seoul-nowon" and sema.branch_of("온라인") is None


def test_seodaemun_culture_hall_list_and_detail():
    from pathlib import Path
    from collector.sources import seodaemun_culture_hall as hall

    d = Path(__file__).parent / "fixtures" / "seodaemun-culture-hall"
    read = lambda name: (d / name).read_text(encoding="utf-8")
    rows = hall.list_rows(read("show-list.html"))
    assert len(rows) == 8 and rows[0] == ("16601.0", date(2026, 12, 25))
    assert sum(end >= date(2026, 12, 6) for _, end in rows) == 1          # 나머지 7건은 끝난 공연
    assert hall.list_rows(read("show-list-page1.html")) == rows           # 쪽 번호가 붙은 주소(링크 뒤에 &page=1)도 같게 읽는다

    x = hall.normalize(read("show-detail-16601.html"), "16601.0", today=date(2026, 12, 6))
    assert x["title"] == "발레뮤지컬 <호두까기 인형>"
    assert (x["start_date"], x["end_date"]) == (date(2026, 12, 24), date(2026, 12, 25))
    assert x["time_text"] == "12.24.(목) 19:30 / 12.25.(금) 14시, 17시"
    assert x["place_text"] == "서대문문화체육회관 대극장"                  # 본문의 '장 소:' 줄
    assert x["target_text"] == "5세 이상 관람가" and x["cost_text"] == "유료 전석 3만원(서대문구민 20%할인)"
    assert x["apply_method"] == "예매처 결제 (※장당 수수료 있음)"         # '온라인 예매 보기' 단추 글자는 뺀다
    assert x["contact"] == "360-8664" and x["region_id"] == "seoul-seodaemun"
    assert "<호두까기 인형>" in x["_raw"]["body"]                         # 꺾쇠 제목이 지워지지 않는다
    assert x["_link"] == "https://cs.sscmc.or.kr/sdmcs/11?action=read&action-value=16601.0"


def test_edu_library_lists_become_drafts():
    from datetime import date
    from collector.common import config
    from collector.sources import edu_library as e
    today = date(2026, 12, 8)
    page = (config.ROOT / "tests/fixtures/goe-library/teach-all").read_text(encoding="utf-8")
    drafts, rows, bad = e.GOE.parse(page, 29, today=today)
    assert rows == 10 and bad == 0 and len(drafts) == 7                 # 끝난 강좌 3건은 넣지 않는다
    d = drafts[0]
    assert d["region_id"] == "gyeonggi-suwon" and d["external_id"] == "h13-4217" and d["time_text"] == "14:00~15:30"
    assert d["start_date"] == date(2026, 12, 12) and d["apply_end"] == date(2026, 12, 9)
    assert d["_link"].startswith("https://lib.goe.go.kr/gglec/module/teach/detail.do?homepage_id=h13&group_idx=228&teach_idx=4217")
    page = (config.ROOT / "tests/fixtures/ice-library/teach-gyeyang").read_text(encoding="utf-8")
    drafts, bad = e.ICE.parse(page, e.ICE.LIBS[1], today=today)
    assert bad == 0 and len(drafts) == 3 and drafts[0]["region_id"] == "incheon-gyeyang"
    assert drafts[0]["target_text"] == "인천시민" and drafts[0]["_link"].endswith("menu_idx=222#9841")
    assert "강사" not in str(drafts[0]["_raw"])                           # 강사 이름은 읽지 않는다


def test_ifac_event_becomes_a_draft_with_region_from_address():
    from datetime import date
    from collector.common import config
    from collector.sources import ifac_events as s
    rows = s.list_rows((config.ROOT / "tests/fixtures/ifac-events/list").read_text(encoding="utf-8"))
    assert len(rows) == 12 and rows[0] == ("13928", "2026.12.08 ~ 2026.12.08")
    f = s.detail_fields((config.ROOT / "tests/fixtures/ifac-events/view").read_text(encoding="utf-8"))
    d = s.normalize("13928", f, today=date(2026, 12, 8))
    assert d["region_id"] == "incheon-michuhol" and d["place_text"] == "문학시어터" and d["target_text"] == "7세 이상"
    assert d["_link"].endswith("eventSn=13928") and d["poster_source"].startswith("https://www.ifac.or.kr/common/image.do")
    assert s.normalize("1", {**f, "address": None}, today=date(2026, 12, 8)) is None      # 주소가 없으면 넣지 않는다
    assert s.normalize("1", f, today=date(2026, 12, 9)) is None                           # 끝난 행사


def test_incheon_reserve_rows_become_drafts():
    from datetime import date
    from collector.common import config
    from collector.sources import incheon_reserve as s
    page = (config.ROOT / "tests/fixtures/incheon-reserve/edu").read_text(encoding="utf-8")
    drafts, rows, bad = s.parse(page, "RE010101", today=date(2026, 12, 8))
    assert rows == 6 and bad == 0 and len(drafts) == 6
    by = {d["external_id"]: d for d in drafts}
    assert by["L-37229"]["region_id"] == "incheon-michuhol" and by["L-37229"]["time_text"] == "15:00~16:00"
    assert by["L-37228"]["region_id"] == "incheon-geomdan"              # 기관 이름 '검단선사박물관'
    assert by["L-37116"]["region_id"] == "incheon"                      # 구를 알 수 없으면 광역으로 둔다
    assert by["L-37229"]["_link"].startswith("https://www.incheon.go.kr/res/RE010101/lctreEdcView?resveGroupSn=")
    assert s.region_of("연수 담당", "3층 연수실") == "incheon" and s.region_of("강화박물관", None) == "incheon-ganghwa"


def test_gg_foundation_lists_become_drafts():
    from datetime import date
    from collector.common import config
    from collector.sources import gg_foundations as g
    today = date(2026, 12, 8)
    drafts, bad = g.ANYANG.parse((config.ROOT / "tests/fixtures/ayac/list").read_text(encoding="utf-8"), today=today)
    assert bad == 0 and drafts and drafts[0]["region_id"] == "gyeonggi-anyang" and drafts[0]["external_id"] == "3332"
    assert drafts[0]["place_text"] == "관악홀" and drafts[0]["start_date"] == date(2026, 12, 12)
    assert drafts[0]["_link"] == "https://ayac.or.kr/base/ayac/performance/read?performanceNo=3332&menuLevel=2&menuNo=1"
    drafts, bad = g.GUNPO.parse((config.ROOT / "tests/fixtures/gunpocf/list").read_text(encoding="utf-8"), today=today)
    assert bad == 0 and len(drafts) == 6 and drafts[0]["region_id"] == "gyeonggi-gunpo"      # 끝난 4건은 넣지 않는다
    assert drafts[0]["title"] == "2027 신년음악회" and drafts[0]["place_text"] == "군포문화예술회관 수리홀"
    assert drafts[0]["subtype"] == "클래식,발레" and drafts[0]["_link"].endswith("advantkList#420")


def test_promote_places_links_halls_and_makes_new_spots():
    from collections import Counter
    from collector.jobs import promote_places as pp
    spots = [{"id": "s1", "name": "예술의전당 [서울]", "region_id": "seoul-seocho", "type": "공연장"}]
    place = lambda i, name, **kw: {"id": i, "name": name, "region_id": "seoul-seocho", "lat": 37.4, "lng": 127.0, "spot_id": None, **kw}
    places = [place("a", "예술의전당 콘서트홀"), place("b", "서울청년센터 서초(2층 강의실)"), place("c", "온라인"),
              place("d", "한 번만 열린 곳"), place("e", "좌표 없는 곳", lat=None)]
    link, make = pp.plan(places, spots, Counter({"a": 4, "b": 3, "c": 9, "d": 1, "e": 5}), 3)
    assert [(p["id"], s["id"]) for p, s in link] == [("a", "s1")]                 # 세부 공간은 있던 관심 장소에 잇는다
    assert [(p["id"], s["name"], s["grade"]) for p, s in make] == [("b", "서울청년센터 서초", "하")]
    assert pp.spot_name("○○공원 관리사무소 앞") is None and pp.spot_type("마포아트센터") == "공연장"
    # 건물 단위 이름, 세 글자 관심 장소('운현궁')는 첫 낱말이 같을 때만 잇는다
    assert pp.spot_name("서울공예박물관 전시3동 1층 교육실") == "서울공예박물관"
    assert pp.building_name("운현궁 일원") == "운현궁" and pp.building_name("서울숲 스튜디오301") == "서울숲 스튜디오301"
    palace = [{"id": "w", "name": "운현궁", "region_id": "seoul-seocho", "type": "역사명소"}]
    assert pp.parent_spot("운현궁 노락당", palace)["id"] == "w" and pp.parent_spot("운현궁앞 카페", palace) is None
    link, make = pp.plan([place("f", "서울공예박물관 전시3동 1층 교육실"), place("g", "서울공예박물관 직물관")],
                         [], Counter({"f": 2, "g": 1}), 1)
    assert [s["name"] for _, s in make] == ["서울공예박물관"] and [(p["id"], s["id"]) for p, s in link] == [("g", "pl-f")]


def test_merge_spots_plan_merges_clear_parents_and_asks_about_the_rest():
    from collector.jobs import merge_spots as ms
    spot = lambda i, name, region="seoul-seocho": {"id": i, "name": name, "region_id": region}
    home = lambda addr, lat=37.48, lng=127.01: {"address": addr, "lat": lat, "lng": lng}
    spots = [spot("a", "예술의전당(한가람미술관)"), spot("b", "예술의전당 [서울]"), spot("c", "갤러리현대", "seoul-jongno"),
             spot("d", "갤러리현대 신관", "seoul-jongno"), spot("e", "서울광장", "seoul-jung"), spot("f", "서울도서관", "seoul-jung"),
             spot("g", "신안산대학교", "gyeonggi-ansan"), spot("h", "안산대학교", "gyeonggi-ansan"),
             spot("i", "갤러리현대 부산점", "seoul-jongno")]
    homes = {"a": home("서울특별시 서초구 남부순환로 2406 한가람미술관"), "b": home("서울 서초구 남부순환로 2406"),
             "c": home("서울 종로구 삼청로 14", 37.5780, 126.9800), "d": home("서울 종로구 삼청로 8", 37.5778, 126.9801),
             "e": home("서울 중구 세종대로 110"), "f": home("서울특별시 중구 세종대로 110 서울도서관"),
             "g": home("경기 안산시 단원구 신안산대학로 135", 37.30, 126.80), "h": home("경기 안산시 상록구 안산대학로 155", 37.31, 126.87),
             "i": home("서울 종로구 평창길 1", 37.61, 126.97)}
    auto, ask = ms.plan(spots, homes)
    assert auto == {"a": "b", "d": "c"}                  # 같은 주소·같은 앞 이름, 그리고 300m 안의 '○○ 신관'
    assert ask == [["e", "f"]]                           # 주소는 같지만 이름이 다르면 사람에게 묻는다
    assert ms.building("서울 종로구 대학로10길 5 지하1층") == ("대학로10길", "5")


def test_merge_spots_does_not_ask_again_about_pairs_kept_apart():
    from collector.jobs import merge_spots as ms

    tasks = [{"status": "skipped", "result": {"spots": ["e", "f"], "deferred": False}},      # 사람이 '따로'로 정함
             {"status": "skipped", "result": {"spots": ["g", "h"], "deferred": True}},       # 보류일 뿐 정하지 않음
             {"status": "done", "result": {"spots": ["i", "j"]}}]
    apart = ms.apart_pairs(tasks)
    assert apart == {frozenset(("e", "f"))}
    live = {"e", "f", "g", "h", "k"}
    assert not ms.worth_asking(["e", "f"], live, apart)              # 이미 정한 짝
    assert not ms.worth_asking(["e", "f", "x"], live, apart)         # 새로 들어온 곳에 행사가 없으면 묻지 않는다
    assert ms.worth_asking(["e", "f", "k"], live, apart)             # 행사가 있는 곳이 새로 들어오면 그 짝만 새로 묻는다
    assert ms.worth_asking(["g", "h"], live, apart) and not ms.worth_asking(["g"], live, apart)


def test_std_data_event_row_becomes_a_draft():
    import json
    from datetime import date
    from collector.common import config
    from collector.sources import std_data
    event = std_data.SOURCES[0]
    data = json.loads((config.ROOT / "tests/fixtures/api/std.tn_pubr_public_pblprfr_event_info_api.json").read_text(encoding="utf-8"))
    row = data["body"]["items"]["item"][0]
    assert event.keep(row, "2020-10-01") and not event.keep(row, "2026-12-08")      # 지난 행사는 받지 않는다
    d = event.normalize(row, today=date(2020, 10, 1))
    assert d["region_id"] == "gyeonggi-anseong" and d["start_date"] == date(2020, 10, 28)
    assert d["_link"] == "http://www.anseong.go.kr/arthall" and d["_place"]["coord_source"] == "public_data"
    assert event.normalize({**row, "homepageUrl": ""}, today=date(2020, 10, 1)) is None    # 원문 주소가 없으면 넣지 않는다
    assert event.normalize({**row, "rdnmadr": "부산광역시 중구 1", "lnmadr": "", "insttNm": "부산광역시 중구"}, today=date(2020, 10, 1)) is None


def test_local_welfare_row_becomes_a_benefit():
    import xml.etree.ElementTree as ET
    from datetime import date
    from collector.common import config
    from collector.sources import local_welfare as m
    root = ET.fromstring((config.ROOT / "tests/fixtures/api/local-welfare.list.xml").read_text(encoding="utf-8"))
    rows = [{c.tag: (c.text or "") for c in item} for item in root.findall("servList")]
    d = m.normalize(rows[0], today=date(2026, 12, 8))
    assert d["region_id"] == "gyeonggi-hwaseong" and d["category"] == "benefit" and d["interests"] == ["일자리"]
    assert d["_link"].startswith("https://www.bokjiro.go.kr/") and d["_place"] is None
    assert m.region_of(rows[1]) is None                       # 수도권 밖
    same = [{"region_id": "gyeonggi-hwaseong", "source_id": "api-gov-benefit", "title": d["title"]}]
    assert m.prepare([d], [], same) == [] and m.prepare([d], [], []) == [d]


def test_tour_attraction_becomes_a_spot_and_skips_existing_names():
    from collector.jobs import load_attractions as m
    row = {"contentid": "126508", "title": "자운암(서울)", "addr1": "서울특별시 관악구 관악로 1 (신림동)",
           "mapx": "126.953853", "mapy": "37.449017", "lclsSystm1": "HS"}
    place, spot = m.attraction(row)
    assert spot["id"] == place["id"] == place["spot_id"] == "ta-126508"
    assert spot["region_id"] == "seoul-gwanak" and spot["name"] == "자운암" and spot["aliases"] == ["자운암(서울)"]
    assert spot["type"] == "역사명소" and spot["grade"] == "하"
    assert (place["lat"], place["lng"]) == (37.449017, 126.953853)
    assert m.attraction({**row, "addr1": ""}) is None                 # 지역을 짐작하지 않는다
    assert m.attraction({**row, "mapx": ""}) is None
    existing = [{"id": "gwanak-x", "region_id": "seoul-gwanak", "name": "자운암", "aliases": []}]
    made, skipped = m.plan([row, {**row, "contentid": "2", "title": "낙성대 공원"}], existing)
    assert [s["name"] for _, s in made] == ["낙성대 공원"] and skipped["같은 이름의 관심 장소가 있음"] == 1
    mine = [{"id": "ta-126508", "region_id": "seoul-gwanak", "name": "자운암", "aliases": [], "grade": "중"}]
    made, skipped = m.plan([row], mine)                                # 다시 돌려도 올린 등급을 덮어쓰지 않는다
    assert made == [] and skipped["이미 넣음"] == 1


def test_collect_apis_alerts_only_when_a_failed_source_is_stale(monkeypatch):
    """해외 서버에서 하루 이틀 연결이 안 되는 것은 알리지 않고, 48시간 넘게 못 받은 출처가 있을 때만 실패로 끝낸다."""
    import sys
    import types
    from collector.jobs import collect_apis as m
    calls = {"ok": 0, "down": 0}

    def source(sid, fails):
        def fetch(fetcher):
            calls[sid] += 1
            if fails:
                raise RuntimeError("요청 실패 (ConnectTimeout)")
            return []
        return types.SimpleNamespace(SOURCE_ID=sid, fetch=fetch, normalize=lambda r, today=None: None)

    class Fake:
        def close(self):
            pass
    monkeypatch.setattr(m, "SOURCES", [source("ok", False), source("down", True)])
    monkeypatch.setattr(m, "api_fetcher", lambda sid: Fake())
    monkeypatch.setattr(m.config, "load_env", lambda: None)
    monkeypatch.setattr(m.config, "run_env", lambda: "actions")
    import collector.pipeline.store as store
    monkeypatch.setattr(store, "expire", lambda today: 0)
    monkeypatch.setattr(store, "save_drafts", lambda sid, drafts: {})
    monkeypatch.setattr(sys, "argv", ["collect_apis"])
    monkeypatch.setattr(m, "hours_since_success", lambda ids: {i: 30.0 for i in ids})
    assert m.main() == 0 and calls["down"] == 2                 # 한 번 더 시도했고, 30시간 전에는 받았으므로 알리지 않음
    monkeypatch.setattr(m, "hours_since_success", lambda ids: {i: 60.0 for i in ids})
    assert m.main() == 1                                         # 48시간 넘게 못 받음
