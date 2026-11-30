"""판정 시험 (docs/04-수집-판정.md 7.4). 판정 코드를 바꾸면 모두 통과해야 한다."""

from datetime import date

from collector.pipeline.judge import Mention, Verdict, judge

TODAY = date(2026, 12, 1)
D = date(2026, 12, 12)
P = "광화문광장"


def m(i, channel="web_search", **kw):
    kw.setdefault("author_key", f"a{i}")
    kw.setdefault("event_date", D)
    kw.setdefault("place_key", P)
    return Mention(id=str(i), channel=channel, **kw)


def test_언급_1건은_제외():
    assert judge([m(1)], today=TODAY).verdict is Verdict.EXCLUDED


def test_독립_언급_2건은_보류():
    j = judge([m(1), m(2)], today=TODAY)
    assert j.verdict is Verdict.HOLD
    assert j.hold_until == date(2026, 12, 8)  # 7일 또는 행사일 중 이른 날


def test_독립_언급_3건_날짜_장소_일치는_공지_확인불가():
    j = judge([m(1), m(2), m(3)], today=TODAY)
    assert j.verdict is Verdict.UNCONFIRMED
    assert j.independent_count == 3


def test_같은_글의_재게시_3건은_1건으로_계산해_제외():
    ms = [m(i, cluster_key="same-text") for i in (1, 2, 3)]
    j = judge(ms, today=TODAY)
    assert j.independent_count == 1
    assert j.verdict is Verdict.EXCLUDED


def test_같은_계정의_반복_글은_1건():
    ms = [m(i, author_key="same") for i in (1, 2, 3)]
    assert judge(ms, today=TODAY).independent_count == 1


def test_언론_기사_1건_단독은_보류():
    assert judge([m(1, channel="press_feed", is_press=True)], today=TODAY).verdict is Verdict.HOLD


def test_언론_기사_1건과_독립_언급_1건은_공지_확인불가():
    j = judge([m(1, channel="press_feed", is_press=True), m(2)], today=TODAY)
    assert j.verdict is Verdict.UNCONFIRMED


def test_같은_보도자료를_옮긴_기사_2건은_1건():
    ms = [m(i, channel="press_feed", is_press=True, cluster_key="pr-1") for i in (1, 2)]
    j = judge(ms, today=TODAY)
    assert j.independent_count == 1
    assert j.verdict is Verdict.HOLD


def test_인스타그램_해시태그_게시물_5건만은_1건으로_계산해_제외():
    ms = [m(i, channel="instagram_hashtag", author_key=None) for i in range(5)]
    j = judge(ms, today=TODAY)
    assert j.independent_count == 1
    assert j.verdict is Verdict.EXCLUDED


def test_사용자_제보_3건만은_1건으로_계산해_제외():
    ms = [m(i, channel="user_report") for i in range(3)]
    j = judge(ms, today=TODAY)
    assert j.independent_count == 1
    assert j.verdict is Verdict.EXCLUDED


def test_독립_언급_3건이나_날짜가_서로_다르면_포함하지_않음():
    ms = [m(1), m(2, event_date=date(2026, 12, 13)), m(3, event_date=date(2026, 12, 14))]
    assert judge(ms, today=TODAY).verdict is not Verdict.UNCONFIRMED


def test_독립_언급_3건이나_장소가_서로_다르면_포함하지_않음():
    ms = [m(1), m(2, place_key="청계광장"), m(3, place_key="인사동")]
    assert judge(ms, today=TODAY).verdict is not Verdict.UNCONFIRMED


def test_공지_확인불가_항목에서_공지_발견은_공지확인으로_승격():
    ms = [m(1), m(2), m(3)]
    assert judge(ms, today=TODAY).verdict is Verdict.UNCONFIRMED
    assert judge(ms, today=TODAY, official_notice_found=True).verdict is Verdict.CONFIRMED


def test_집회_성격의_후보는_사람_확인():
    ms = [m(1), m(2), m(3)]
    assert judge(ms, today=TODAY, rally_suspect=True).verdict is Verdict.NEEDS_REVIEW
    assert judge(ms, today=TODAY, rally_suspect=True,
                 official_notice_found=True).verdict is Verdict.NEEDS_REVIEW


def test_보류_후_7일_경과_추가_언급_없으면_제외():
    ms = [m(1, event_date=date(2026, 12, 30)), m(2, event_date=date(2026, 12, 30))]
    held = date(2026, 12, 1)
    assert judge(ms, today=date(2026, 12, 8), hold_started=held).verdict is Verdict.HOLD
    assert judge(ms, today=date(2026, 12, 9), hold_started=held).verdict is Verdict.EXCLUDED


def test_보류는_행사일이_먼저_오면_행사일까지():
    ms = [m(1, event_date=date(2026, 12, 3)), m(2, event_date=date(2026, 12, 3))]
    held = date(2026, 12, 1)
    assert judge(ms, today=date(2026, 12, 3), hold_started=held).verdict is Verdict.HOLD
    assert judge(ms, today=date(2026, 12, 4), hold_started=held).verdict is Verdict.EXCLUDED


def test_제외된_후보도_새_언급이_들어오면_다시_평가():
    assert judge([m(1)], today=TODAY).verdict is Verdict.EXCLUDED
    assert judge([m(1), m(2), m(3)], today=TODAY).verdict is Verdict.UNCONFIRMED


def test_날짜나_장소가_없는_글과_제외_사유가_있는_글은_세지_않음():
    ms = [
        m(1),
        m(2),
        m(3, event_date=None),
        m(4, place_key=None),
        m(5, exclude_reason="과거 연도의 행사"),
        m(6, exclude_reason="남의 말을 옮기기만 한 글"),
    ]
    j = judge(ms, today=TODAY)
    assert j.independent_count == 2
    assert j.verdict is Verdict.HOLD
