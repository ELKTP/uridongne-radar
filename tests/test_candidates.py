from datetime import date

from collector.jobs.judge_candidates import agreed, item_row, match_item, to_judge
from collector.pipeline import candidates as cd
from collector.pipeline import judge as jd

TODAY = date(2026, 12, 2)


def mention(i, author=None, sim=None, press=False, day="2026-12-11", place="청계광장 일대"):
    return {"id": f"m{i}", "channel": "web_search", "author_hash": author or f"a{i}", "simhash": sim,
            "is_press": press, "event_date": day, "place_text": place, "exclude_reason": None,
            "created_at": f"2026-12-02T00:00:{i:02d}", "url": f"https://x{i}.kr/1"}


def test_name_variants_are_the_same_event():
    assert cd.core_name("[서울시] 2026 서울라이트 광화문 [윤슬 : 시간의 수면]") == "서울라이트광화문"
    assert cd.same_name("2026광화문마켓", "광화문마켓2026")
    assert cd.same_name("제12회 인사동 플리마켓", "인사동 플리마켓 (겨울)")
    assert not cd.same_name("2026광화문크리스마스마켓", "2026 광화문마켓")
    assert not cd.same_name("서울윈터페스티벌", "서울라이트 광화문")
    assert cd.core_name("[전시]") == "전시"


def test_candidate_is_found_only_at_same_spot_and_date():
    c = {"id": "c1", "spot_id": "s1", "start_date": "2026-12-11", "name_norm": "2026광화문마켓", "trace_log": []}
    assert cd.find([c], "s1", "광화문 마켓 2026", "2026-12-11") is c
    assert cd.find([c], "s2", "광화문 마켓 2026", "2026-12-11") is None
    assert cd.find([c], "s1", "광화문 마켓 2026", "2026-12-12") is None
    c["trace_log"] = [{"merged_into": "c0"}]
    assert cd.find([c], "s1", "광화문 마켓 2026", "2026-12-11") is None


def test_same_author_or_near_copy_counts_once():
    rows = [mention(1, author="a", sim="00000000000000ff"), mention(2, author="a", sim="ffffffff00000000"),
            mention(3, sim="00000000000000fe"), mention(4, sim="0f0f0f0f0f0f0f0f")]
    keys = cd.cluster_keys(rows)
    assert keys["m1"] == keys["m2"] == keys["m3"] != keys["m4"]
    j = jd.judge(to_judge(rows, "s1"), today=TODAY)
    assert j.independent_count == 2 and j.verdict is jd.Verdict.HOLD


def test_three_independent_mentions_become_unconfirmed_and_press_needs_two():
    assert jd.judge(to_judge([mention(i) for i in (1, 2, 3)], "s1"), today=TODAY).verdict is jd.Verdict.UNCONFIRMED
    rows = [mention(1, press=True), mention(2)]
    assert jd.judge(to_judge(rows, "s1"), today=TODAY).verdict is jd.Verdict.UNCONFIRMED


def test_candidate_matches_confirmed_item_by_name_and_period():
    item = {"id": "i1", "region_id": "r", "title": "2026 서울빛초롱축제", "start_date": "2026-12-11",
            "end_date": "2027-01-31"}
    cand = {"region_id": "r", "name_norm": "서울빛초롱축제", "start_date": "2026-12-12", "end_date": None}
    assert match_item(cand, [item]) is item
    assert match_item({**cand, "start_date": "2027-03-01"}, [item]) is None
    assert match_item({**cand, "name_norm": "청계천의빛"}, [item]) is None


def test_unconfirmed_item_fills_only_agreed_values():
    cand = {"id": "c1", "region_id": "r", "name_norm": "2026청계천의빛", "start_date": "2026-12-11",
            "trace_log": [{"title": "2026 청계천의 빛", "end_date": "2026-12-31"},
                          {"title": "청계천의 빛", "end_date": "2026-12-31"},
                          {"title": "2026 청계천의 빛", "end_date": "2027-01-03"}]}
    rows = [mention(1), mention(2, place="청계천"), mention(3, place="청계광장")]
    spot = {"id": "s1", "name": "청계광장", "type": "광장"}
    row = item_row(cand, rows, 3, spot, [{"id": "p1", "name": "청계광장"}])
    assert row["title"] == "2026 청계천의 빛" and row["end_date"] == "2026-12-31"
    assert row["place_text"] is None and row["place_id"] == "p1"          # 장소 표기가 엇갈리면 확인되지 않음
    assert row["verify_level"] == "unconfirmed" and row["category"] == "private_public_space"
    assert "organizer" in row["unknown_fields"]
    assert agreed(["a", "b"]) is None and agreed(["a", "a", "b"]) == "a"


def test_deferred_pages_are_planned_gently_and_tasks_keep_only_unread():
    from collector.jobs import discover_web as dw
    from collector.jobs.read_deferred import left_after, plan
    d = lambda u: {"url": u, "title": u, "reason": dw.DEFERRED}
    t1 = {"id": "t1", "created_at": "1", "result": {"urls": [
        d("https://a.go.kr/1"), d("https://a.go.kr/2"), d("https://a.go.kr/3"), d("https://a.go.kr/4"),
        {"url": "https://blog.kr/1", "title": "", "reason": "응답 404"}]}}
    t2 = {"id": "t2", "created_at": "2", "result": {"urls": [d("https://a.go.kr/1"), d("https://b.or.kr/1"),
                                                           d("https://stopped.go.kr/1")]}}
    todo = plan([t2, t1], {"stopped.go.kr"})
    assert [e["url"] for _, e in todo] == ["https://a.go.kr/1", "https://a.go.kr/2", "https://a.go.kr/3",
                                           "https://b.or.kr/1"]          # 호스트당 3쪽, 차단된 곳과 중복은 뺌
    assert len(plan([t1, t2], set(), total=2)) == 2
    left = left_after(t1, {"https://a.go.kr/1": None, "https://a.go.kr/2": "PC 에서도 열지 못함: 응답 500"})
    assert [u["url"] for u in left] == ["https://a.go.kr/2", "https://a.go.kr/3", "https://a.go.kr/4",
                                        "https://blog.kr/1"]
    assert left[0]["reason"].startswith("PC 에서도") and left[1]["reason"] == dw.DEFERRED


def notice(**cells):
    cell = lambda v, q=None: {"value": v, "quote": q or v}
    base = {"category": "private_public_space", "title": cell("광화문 겨울 장터"),
            "start_date": cell("2026-12-12", "2026. 12. 12.(토)"), "place_text": cell("광화문광장 놀이마당")}
    return {"is_target": True, "items": [{**base, **cells}]}


NOTICE = "광화문 겨울 장터\n일시: 2026. 12. 12.(토) 11시\n장소: 광화문광장 놀이마당\n주최: 서울시"


def test_official_notice_is_added_only_when_everything_checks_out():
    from collector.pipeline import official as of
    c, category, problems = of.accept(notice(), NOTICE, ["광화문광장"], TODAY)
    assert c and not problems and category == "private_public_space" and c.values["start_date"] == "2026-12-12"
    two = {"is_target": True, "items": notice()["items"] * 2}
    assert of.accept(two, NOTICE, ["광화문광장"], TODAY)[0] is None                 # 목록 화면
    assert "끝난" in of.accept(notice(), NOTICE, ["광화문광장"], date(2026, 12, 20))[2][0]
    assert of.accept(notice(), NOTICE, ["익선동"], TODAY)[0] is None                  # 다른 장소
    bad_day = notice(start_date={"value": "2026-12-12", "quote": "2026. 12. 12.(금)"})
    assert of.accept(bad_day, NOTICE.replace("(토)", "(금)"), ["광화문광장"], TODAY)[0] is None   # 요일 불일치
    no_place = notice(place_text={"value": "세종로공원", "quote": "세종로공원"})
    assert "장소" in " ".join(of.accept(no_place, NOTICE, ["광화문광장"], TODAY)[2])
    rally = notice(title={"value": "광화문 겨울 장터", "quote": "광화문 겨울 장터"}, details=[{"kind": "content", "text": "정부 규탄 결의대회", "quote": "주최: 서울시"}])
    assert "집회" in " ".join(of.accept(rally, NOTICE, ["광화문광장"], TODAY)[2])
    item = {"title": "2026 광화문 겨울 장터", "start_date": "2026-12-10", "end_date": "2026-12-14"}
    assert of.same_item(c.values, [item]) is item


def test_repeat_hosts_and_host_registration_row():
    from collector.pipeline import manual, official as of
    pairs = [("a.kr", "s1", f"https://a.kr/{i}") for i in range(3)] + [("a.kr", "s1", "https://a.kr/0")] + \
        [("b.kr", "s1", f"https://b.kr/{i}") for i in range(2)] + [("c.go.kr", "s1", f"https://c.go.kr/{i}") for i in range(4)]
    assert [(h, s, len(u)) for h, s, u in of.repeat_hosts(pairs, lambda h: h == "c.go.kr")] == [("a.kr", "s1", 3)]
    row = manual.host_source("www2.Some-Org.kr", "어느 재단")
    assert row["id"] == "host-www2-some-org-kr" and row["added_by"] == "repeat_source" and row["run_env"] == "pc"


def test_new_region_gets_an_area_spot_and_busy_facilities():
    from collector.jobs.onboard_regions import area_spot, facility_spots
    from collector.jobs.discover_web import spot_words
    jung = {"id": "seoul-jung", "name": "서울 중구"}
    spot = area_spot(jung)
    assert spot["id"] == "seoul-jung-area" and spot["grade"] == "하" and spot["status"] == "active"
    assert spot_words(spot) == ["서울 중구", "서울시 중구", "서울특별시 중구"]      # '중구' 만으로는 쓰지 않는다
    assert "수원시" in area_spot({"id": "gyeonggi-suwon", "name": "경기 수원시"})["aliases"]
    facilities = [{"FAC_NAME": "DDP(동대문디자인플라자)", "GNGU": "중구"}, {"FAC_NAME": "남산골한옥마을", "GNGU": "중구"},
                  {"FAC_NAME": "세종문화회관", "GNGU": "종로구"}, {"FAC_NAME": "홀", "GNGU": "중구"}]
    places = ["남산골한옥마을 천우각", "남산골한옥마을", "DDP(동대문디자인플라자) 아트홀", "세종문화회관 대극장", "세종문화회관"]
    assert [s["name"] for s in facility_spots(jung, facilities, places)] == ["남산골한옥마을"]


def test_golden_scoring():
    from collector.jobs.score_golden import score_document, score_group
    answer = {"start_date": "2026-12-12", "end_date": "2026-12-12", "apply_start": None, "apply_end": "2026-12-11"}
    assert score_document(answer, dict(answer)) == (4, [])
    got, wrong = score_document(answer, {**answer, "apply_end": None})
    assert got == 3 and "apply_end" in wrong[0]
    rows = [{**mention(1), "candidate_id": "c1"}, {**mention(2), "candidate_id": "c1"}]
    group = {"urls": [r["url"] for r in rows], "answer": {"independent_count": 2, "status": "hold"}}
    assert score_group(group, rows, {"c1": {"status": "hold"}}) == []
    assert "판정" in score_group(group, rows, {"c1": {"status": "excluded"}})[0]
    rows[1]["candidate_id"] = "c2"
    assert "묶이지" in score_group(group, rows, {"c1": {}, "c2": {}})[0]


def test_busy_existing_spots_are_picked_for_a_new_region():
    from collector.jobs.onboard_regions import busy_spots
    spots = [{"id": "kc-1", "name": "수원 SK아트리움"}, {"id": "kc-2", "name": "경기아트센터"}, {"id": "kc-3", "name": "홀"}]
    places = ["경기아트센터 대극장", "경기아트센터 소극장", "수원 SK아트리움 대공연장", "어느 홀"]
    assert [s["id"] for s in busy_spots(spots, places)] == ["kc-2"]


def test_문화시설_목록의_장소는_고른_사람이_있거나_등급을_올렸을_때만_탐색한다():
    from collector.discover.web_search import explored
    assert explored({"id": "sdm-hongje-falls", "grade": "하", "registrant_count": 0})
    assert not explored({"id": "kc-1", "grade": "하", "registrant_count": 0})
    assert explored({"id": "kc-1", "grade": "하", "registrant_count": 2})
    assert explored({"id": "kc-1", "grade": "중", "registrant_count": 0})
    assert not explored({"id": "ta-1", "grade": "하", "registrant_count": 0})   # 관광지 목록도 같다
    assert explored({"id": "ta-1", "grade": "중", "registrant_count": 0})


def test_등급_올림은_같은_지역의_같은_이름을_찾고_운영자가_만든_곳을_먼저_고른다():
    from collector.jobs.load_seed import promote_targets
    existing = [{"id": "kc-9", "region_id": "seoul-jung", "name": "서울도서관"},
                {"id": "seoul-jung-f2", "region_id": "seoul-jung", "name": "서울도서관"},
                {"id": "kc-3", "region_id": "seoul-mapo", "name": "마포아트센터"},
                {"id": "kc-4", "region_id": "seoul-jongno", "name": "마포아트센터"}]
    promotes = [{"region": "seoul-jung", "name": "서울도서관", "grade": "중"},
                {"region": "seoul-mapo", "name": "마포아트센터", "grade": "상"},
                {"region": "seoul-mapo", "name": "없는 곳", "grade": "중"}]
    found, missing = promote_targets(promotes, existing)
    assert found == [("seoul-jung-f2", "중"), ("kc-3", "상")]
    assert missing == ["seoul-mapo 없는 곳"]


def test_시드_파일은_모든_지역에서_문제가_없다():
    from collector.jobs.check_registry import all_spots, check
    problems, summary = check()
    assert problems == []
    assert summary["rate"] == 1.0
    assert {"seoul-jongno", "seoul-mapo", "incheon-yeonsu"} <= {s["region"] for s in all_spots()}


def test_지역_시드_파일이_있는_곳은_탐색을_시작한_지역으로_올린다():
    from collector.jobs.load_seed import region_rows
    rows = {r["id"]: r["status"] for r in region_rows({"seoul-mapo", "incheon-yeonsu", "seoul-jongno"})}
    assert rows["seoul-mapo"] == "running" and rows["incheon-yeonsu"] == "running"
    assert rows["seoul-jongno"] == "pilot" and rows["seoul-yongsan"] == "building"


def test_탐색_순서는_등급_등록자_오래된_순이고_제한만큼만_고른다():
    from collector.discover.web_search import in_order
    spots = [{"id": "a", "grade": "중", "registrant_count": 0, "last_discovered_at": "2026-12-03T09:00:00+09:00"},
             {"id": "b", "grade": "상", "registrant_count": 0, "last_discovered_at": "2026-12-04T09:00:00+09:00"},
             {"id": "c", "grade": "상", "registrant_count": 0, "last_discovered_at": None},
             {"id": "d", "grade": "중", "registrant_count": 2, "last_discovered_at": "2026-12-04T09:00:00+09:00"}]
    assert [s["id"] for s in in_order(spots)] == ["c", "b", "d", "a"]
    assert [s["id"] for s in in_order(spots, 2)] == ["c", "b"]


def test_공지의_행사가_탐색한_장소를_가리키는지_이름과_별칭으로_본다():
    from collector.pipeline.official import at_words
    values = {"title": "겨울 빛 축제", "place_text": "서울 광장 일대"}
    assert at_words(values, ["서울광장"])
    assert not at_words(values, ["청계광장", "광화문광장"])
