"""공지 추출의 검사 (prompts/runtime/extract-notice.md 의 '코드가 하는 검사').

모델의 답을 그대로 믿지 않는다. 근거 구절이 자료에 글자 그대로 있는 값만 남기고,
날짜 규칙을 어기면 문제로 적는다. 모델을 부르는 일은 작업(jobs) 쪽이 한다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

TEXT_FIELDS = ("title", "time_text", "place_text", "organizer", "target", "cost",
               "apply_method", "contact", "region_text")
DATE_FIELDS = ("start_date", "end_date", "apply_start", "apply_end")
DETAIL_KINDS = {"content", "cast", "scale", "intent"}
MAX_DETAILS = 7
_MOBILE = re.compile(r"01[016789][-.\s]?\d{3,4}[-.\s]?\d{4}")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def personal(text: str | None) -> bool:
    """휴대전화 번호나 이메일 주소가 들어 있는가. 이런 글은 화면에 싣지 않는다."""
    return bool(_MOBILE.search(text or "") or _EMAIL.search(text or ""))
_WEEKDAYS = "월화수목금토일"
# '2026. 12. 4.(금)' 처럼 날짜 바로 뒤에 요일이 붙은 표기
_DATE_WITH_DAY = re.compile(r"(\d{4})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})\s*[.일]?\s*\(\s*([월화수목금토일])")


def squash(text: str | None) -> str:
    """공백 정규화: 모든 공백을 지운다. 대조에 허용되는 유일한 느슨함이다."""
    return re.sub(r"\s+", "", text or "")


@dataclass
class Checked:
    values: dict[str, str] = field(default_factory=dict)      # 근거가 확인된 값
    quotes: dict[str, str] = field(default_factory=dict)      # 값마다의 근거 구절
    details: list[dict] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)          # 근거가 없어 버린 필드
    problems: list[str] = field(default_factory=list)         # 검수가 필요한 이유


def _date(value) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def check_item(item: dict, material: str) -> Checked:
    """추출 항목 하나를 자료와 대조한다."""
    out, flat = Checked(), squash(material)

    def supported(quote) -> bool:
        q = squash(quote)
        return len(q) >= 2 and q in flat

    for name in TEXT_FIELDS + DATE_FIELDS:
        cell = item.get(name) or {}
        value, quote = cell.get("value"), cell.get("quote")
        if name in DATE_FIELDS and cell.get("year_missing"):
            out.problems.append(f"{name}: 연도가 자료에 없음")
            continue
        if value in (None, ""):
            continue
        if not supported(quote):
            out.dropped.append(name)
            continue
        if name in DATE_FIELDS:
            d = _date(value)
            if not d:
                out.dropped.append(name)
                continue
            m = _DATE_WITH_DAY.search(str(quote))
            if m and (int(m.group(1)), int(m.group(2)), int(m.group(3))) == (d.year, d.month, d.day) \
                    and _WEEKDAYS[d.weekday()] != m.group(4):
                out.problems.append(f"{name}: 날짜 {d} 와 요일 ({m.group(4)}) 이 맞지 않음")
        if name == "contact" and personal(str(value)):
            out.dropped.append(name)           # 휴대전화·이메일은 싣지 않는다
            continue
        out.values[name], out.quotes[name] = str(value).strip(), str(quote).strip()

    v = out.values
    start, end = _date(v.get("start_date", "")), _date(v.get("end_date", ""))
    if start and end and start > end:
        out.problems.append("시작일이 종료일보다 늦음")
    apply_end = _date(v.get("apply_end", ""))
    if apply_end and (end or start) and apply_end > (end or start):
        out.problems.append("신청 마감이 행사일보다 늦음")
    if "title" not in v or "start_date" not in v:
        out.problems.append("명칭이나 시작일의 근거를 확인하지 못함")

    for line in item.get("details") or []:
        text, quote = (line.get("text") or "").strip(), line.get("quote")
        if len(out.details) >= MAX_DETAILS or not text or line.get("kind") not in DETAIL_KINDS:
            continue
        if supported(quote) and not personal(text):
            out.details.append({"ord": len(out.details) + 1, "kind": line["kind"],
                                "sentence": text, "quote": str(quote).strip()})
    return out


def check_reply(data: dict | None, material: str) -> tuple[list[Checked], list[str]]:
    """답 전체를 검사한다. (항목별 결과, 답 수준의 문제)"""
    if data is None or not isinstance(data.get("items"), list):
        return [], ["JSON 양식이 맞지 않음"]
    if data.get("is_target") is False:
        return [], [f"행사·혜택 공지가 아니라고 판단: {data.get('not_target_reason')}"]
    items = [check_item(i, material) for i in data["items"] if isinstance(i, dict)]
    return items, ([] if items else ["추출된 항목이 없음"])
