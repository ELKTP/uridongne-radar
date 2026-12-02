from collector.pipeline.manual import clean_form, clean_place, unknown_of
from collector.pipeline.store import protected


def test_blank_fields_are_not_saved_and_spaces_are_tidied():
    values, errors = clean_form({"target_text": "  성인   15명 ", "cost_text": "", "x": "y"}, new=False)
    assert values == {"target_text": "성인 15명"} and not errors


def test_dates_must_be_real_and_in_order():
    _, errors = clean_form({"apply_start": "2026-13-01"}, new=False)
    assert any("날짜" in e for e in errors)
    _, errors = clean_form({"apply_start": "2026-12-05", "apply_end": "2026-12-01"}, new=False)
    assert any("신청 시작일" in e for e in errors)


def test_mobile_number_is_refused():
    _, errors = clean_form({"contact": "담당 010-1234-5678"}, new=False)
    assert any("휴대전화" in e for e in errors)
    _, errors = clean_form({"contact": "청운문학도서관 02-123-4567"}, new=False)
    assert not errors


def test_new_item_needs_title_date_address_category():
    _, errors = clean_form({}, new=True)
    assert len(errors) == 4
    values, errors = clean_form({"title": "<겨울> 특강", "start_date": "2026-12-05",
                                 "url": "https://example.org/a?b=1", "category": "public_event"}, new=True)
    assert not errors and values["title"] == "<겨울> 특강"


def test_unknown_fields_follow_empty_columns():
    assert "cost_text" in unknown_of({"target_text": "성인"})
    assert "target_text" not in unknown_of({"target_text": "성인"})


def test_place_needs_coordinates_inside_seoul():
    place, errors = clean_place({"name": "창신소담도서관", "lat": "37.5759", "lng": "127.0100"})
    assert not errors and place["coord_source"] == "operator" and place["id"].startswith("op-")
    assert clean_place({"name": "x", "lat": "127.01", "lng": "37.57"})[1]     # 위도·경도 뒤바뀜
    assert clean_place({"name": "x", "lat": "", "lng": ""})[1]


def test_recollect_keeps_human_and_model_values():
    filled = {"human": {"cost_text", "place_id"}, "model": {"target_text", "contact", "_extracted"}}
    row = {"cost_text": "무료", "place_id": "p1", "target_text": None, "contact": "02-1"}
    # 사람이 넣은 칸은 언제나, 모델이 채운 칸은 수집기가 못 읽었을 때만 지킨다.
    assert protected(row, filled) == {"cost_text", "place_id", "target_text"}
    assert protected(row, {}) == set()


def test_spot_from_request_is_weekly_and_stable():
    from collector.pipeline import manual as m
    req = {"region_id": "seoul-jung", "name": "  남산골   한옥마을 "}
    spot = m.spot_from_request(req, "문화시설")
    assert spot["name"] == "남산골 한옥마을" and spot["grade"] == "하" and spot["status"] == "active"
    assert spot["id"] == m.spot_from_request({**req, "name": "남산골 한옥마을"}, "공원")["id"] and spot["id"].startswith("u-")
    assert m.spot_from_request(req, "아무거나")["type"] == "기타"
