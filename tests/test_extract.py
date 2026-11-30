from collector.common import llm
from collector.pipeline.extract import check_item, check_reply

MATERIAL = """강좌기간: 2026-12-04 ~ 2026-12-18
○ 일시 : 2026. 12. 4.(금) ~ 12. 18.(금) 저녁 7시
○ 대상 : 성인 15명
○ 참가비 : 10,000원
문의 02-123-4567 / 담당 010-1111-2222"""


def cell(value, quote, **extra):
    return {"value": value, "quote": quote, **extra}


def item(**fields):
    base = {"title": cell("해금 특강", "저녁 7시"), "start_date": cell("2026-12-04", "2026-12-04")}
    return {**base, **fields}


def test_value_kept_only_when_quote_is_in_material():
    r = check_item(item(cost=cell("10,000원", "참가비 : 10,000원"),
                        target=cell("성인", "성인 누구나")), MATERIAL)
    assert r.values["cost"] == "10,000원"
    assert "target" not in r.values and "target" in r.dropped


def test_quote_may_differ_only_in_whitespace():
    r = check_item(item(target=cell("성인 15명", "대상 :  성인\n15명")), MATERIAL)
    assert r.values["target"] == "성인 15명"


def test_missing_year_goes_to_review():
    r = check_item(item(end_date=cell(None, "12. 18.(금)", year_missing=True)), MATERIAL)
    assert "end_date" not in r.values and any("연도" in p for p in r.problems)


def test_weekday_mismatch_is_a_problem():
    r = check_item(item(start_date=cell("2026-12-04", "2026. 12. 4.(금)")), MATERIAL)
    assert not r.problems                       # 2026-12-04 는 금요일
    material = MATERIAL.replace("12. 4.(금)", "12. 4.(목)")
    r = check_item(item(start_date=cell("2026-12-04", "2026. 12. 4.(목)")), material)
    assert any("요일" in p for p in r.problems)


def test_date_order_and_required_fields():
    r = check_item(item(end_date=cell("2026-12-01", "2026-12-04")), MATERIAL)
    assert "시작일이 종료일보다 늦음" in r.problems
    r = check_item({"title": cell("해금 특강", "자료에 없는 구절")}, MATERIAL)
    assert any("명칭이나 시작일" in p for p in r.problems)


def test_mobile_number_is_never_kept():
    r = check_item(item(contact=cell("010-1111-2222", "담당 010-1111-2222")), MATERIAL)
    assert "contact" not in r.values


def test_details_need_quotes_and_stop_at_seven():
    lines = [{"kind": "content", "text": f"문장 {i}", "quote": "성인 15명"} for i in range(9)]
    lines.insert(0, {"kind": "content", "text": "지어낸 문장", "quote": "없는 구절"})
    r = check_item(item(details=lines), MATERIAL)
    assert len(r.details) == 7 and all(d["sentence"] != "지어낸 문장" for d in r.details)


def test_reply_level_checks():
    assert check_reply(None, MATERIAL)[1] == ["JSON 양식이 맞지 않음"]
    assert "아니라고 판단" in check_reply({"is_target": False, "items": []}, MATERIAL)[1][0]


def test_prompt_file_and_json_reading():
    system, template = llm.load_prompt("extract-notice")
    assert system.startswith("당신은") and "<자료>" in template
    assert "{{" not in llm.fill(template, {"제목": "x"})
    assert llm.parse_json('```json\n{"items": []}\n```') == {"items": []}
    assert llm.parse_json("설명입니다 {") is None
