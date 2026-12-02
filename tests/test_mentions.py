from datetime import date
from types import SimpleNamespace as NS

from collector.common import llm
from collector.discover import web_search
from collector.pipeline import mentions as mt

TODAY = date(2026, 12, 2)
TEXT = """인사동 겨울 플리마켓이 2026년 12월 12일(토) 인사동 쌈지길 마당에서 열린다.
주최는 인사동 상인회이며 2026년 12월 13일까지 이어진다."""


def cell(value, quote, **extra):
    return {"value": value, "quote": quote, **extra}


def answer(flags=None, **fields):
    base = {"title": cell("인사동 겨울 플리마켓", "인사동 겨울 플리마켓"),
            "start_date": cell("2026-12-12", "2026년 12월 12일(토)"),
            "place_text": cell("인사동 쌈지길 마당", "인사동 쌈지길 마당")}
    return {"events": [{**base, **fields}], "flags": flags or {}}


def test_usable_mention_keeps_only_quoted_values():
    ev = mt.check_mention(answer(organizer_hint=cell("종로구청", "종로구청 주최")), TEXT, today=TODAY)[0]
    assert ev.exclude_reason is None and ev.values["start_date"] == "2026-12-12"
    assert "organizer_hint" not in ev.values


def test_missing_date_or_place_is_not_counted():
    ev = mt.check_mention(answer(place_text=cell("광화문", "광화문 어딘가")), TEXT, today=TODAY)[0]
    assert ev.exclude_reason == "날짜나 장소가 없음"
    ev = mt.check_mention(answer(start_date=cell(None, "12월 12일", year_missing=True)), TEXT, today=TODAY)[0]
    assert ev.exclude_reason == "날짜나 장소가 없음"


def test_past_hearsay_money_and_rally_are_excluded():
    past = mt.check_mention(answer(), TEXT, today=date(2026, 12, 20))[0]
    assert past.exclude_reason == "지난 행사"
    assert "옮기기만" in mt.check_mention(answer({"hearsay": True}), TEXT, today=TODAY)[0].exclude_reason
    assert "금전" in mt.check_mention(answer({"asks_money_or_personal_info": True}), TEXT, today=TODAY)[0].exclude_reason
    rally = mt.check_mention(answer({"looks_like_rally": True}), TEXT, today=TODAY)[0]
    assert rally.rally and "집회" in rally.exclude_reason


def test_broken_answer_and_untitled_event():
    assert mt.check_mention(None, TEXT, today=TODAY) is None
    assert mt.check_mention(answer(title=cell("없는 행사", "없는 구절")), TEXT, today=TODAY) == []


def test_url_author_press_and_fingerprint():
    assert mt.normalize_url("HTTPS://Example.org/a?utm_source=x&id=3#top") == "https://example.org/a?id=3"
    assert mt.author_hash("https://blog.naver.com/aaa/1") != mt.author_hash("https://blog.naver.com/bbb/1")
    assert mt.author_hash("https://www.yna.co.kr/view/1") == mt.author_hash("https://www.yna.co.kr/view/2")
    assert mt.is_press("https://news.kbs.co.kr/a", {"kbs.co.kr"}) and not mt.is_press("https://notkbs.co.kr", {"kbs.co.kr"})
    near = bin(int(mt.simhash(TEXT), 16) ^ int(mt.simhash(TEXT + " 끝."), 16)).count("1")
    far = bin(int(mt.simhash(TEXT), 16) ^ int(mt.simhash("전혀 다른 내용의 글이다. 날씨가 맑고 바람이 분다."), 16)).count("1")
    assert near < far


def test_page_text_drops_scripts_and_tags():
    text = mt.page_text("<html><script>var a=1</script><nav>메뉴</nav><p>본문 <b>글</b></p><p>둘째</p></html>")
    assert text == "본문 글\n둘째"


def test_only_addresses_returned_by_the_search_tool_are_used():
    result = NS(type="web_search_tool_result", content=[NS(url="https://a.kr/1?utm_source=x", title="가"),
                                                        NS(url="https://b.kr/2", title="나")])
    error = NS(type="web_search_tool_result", content=NS(error_code="unavailable"))
    text = '{"results": [{"url": "https://a.kr/1"}, {"url": "https://made-up.kr/9"}, {"url": "https://a.kr/1"}]}'
    reply = llm.Reply(text, "m", 0, 0, 0.0, [result, error, NS(type="text")], 1)
    picked, found = web_search.pick_urls(reply)
    assert picked == [{"url": "https://a.kr/1", "title": "가"}] and len(found) == 2


def test_queries_carry_year_and_month():
    qs = web_search.queries("인사동", TODAY)
    assert len(qs) == 3 and all("2026년 12월" in q and q.startswith("인사동") for q in qs)


def test_grade_cadence_and_resting_of_empty_queries():
    from datetime import timedelta
    day = lambda n: TODAY - timedelta(days=n)
    assert web_search.spot_due("상", day(1), TODAY) and not web_search.spot_due("상", TODAY, TODAY)
    assert web_search.spot_due("중", day(2), TODAY) and not web_search.spot_due("중", day(1), TODAY)
    assert web_search.spot_due("하", day(7), TODAY) and not web_search.spot_due("하", day(6), TODAY)
    assert web_search.spot_due("하", None, TODAY)
    stat = lambda streak, n: {"empty_streak": streak, "last_run_on": day(n).isoformat()}
    assert web_search.query_due(None, TODAY) and web_search.query_due(stat(2, 1), TODAY)
    assert not web_search.query_due(stat(3, 1), TODAY) and web_search.query_due(stat(3, 7), TODAY)


def test_event_must_be_at_the_searched_spot():
    from collector.jobs.discover_web import at_spot, spot_words
    words = spot_words({"name": "삼청동·북촌", "aliases": ["북촌한옥마을"]})
    assert words == ["삼청동", "북촌", "북촌한옥마을"]
    assert spot_words({"name": "경복궁 일대", "aliases": []}) == ["경복궁"]
    ev = mt.check_mention(answer(), TEXT, today=TODAY)[0]
    assert at_spot(ev, ["인사동"]) and not at_spot(ev, ["익선동"])
