"""공공 API 행을 항목 초안으로 바꿀 때 함께 쓰는 도구.

공공 API 데이터는 이미 구조화돼 있으므로 LLM 을 거치지 않는다 (docs/04 4.2).
값을 지어내지 않는다. 비어 있으면 None 으로 두고 unknown_fields 에 적는다.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
from datetime import date

from collector.common import config
from collector.pipeline.extract import personal

MAX_DETAIL_LINES = 7
MAX_LINE_CHARS = 300

# 시범 지역 주변의 좌표 범위 (서울). 벗어나면 좌표가 없는 것으로 본다.
# 수도권(서울·경기·인천) 바깥의 좌표는 잘못된 값으로 본다.
LAT_RANGE = (36.85, 38.35)
LNG_RANGE = (126.00, 127.95)

_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"[ \t 　]+")
_MOBILE = re.compile(r"01[016789][-.\s]?\d{3,4}[-.\s]?\d{4}")
# 문의처에 남길 것: 전화번호와, 기관·부서 이름으로 볼 수 있는 낱말. 그 밖(사람 이름, 직함, 안내 문구)은 버린다.
_PHONE = re.compile(r"(?:\(?0\d{1,2}\)?[-.\s]?)?\d{3,4}[-.]\d{4}|(?<![\d-])1\d{2,3}(?![\d-])")
_WORD = re.compile(r"[가-힣A-Za-z]+")
_JOB = re.compile(r"(?:주무관|사무관|서기관|주사보?|대리|과장|차장|부장|팀장|주임|계장|실장|국장|사원|컨설턴트|매니저|담당자?|책임|선임|수석|선생님?|간사)님?$")
_DATE = re.compile(r"(20\d{2})[-.](\d{1,2})[-.](\d{1,2})")

# "확인되지 않음"으로 표시할 수 있는 필드
CHECK_UNKNOWN = ("time_text", "place_text", "organizer", "target_text", "cost_text",
                 "apply_method", "contact")


def clean(value) -> str | None:
    """앞뒤 공백과 HTML 꼬리표를 걷어 낸다. 비면 None."""
    if value is None:
        return None
    text = html.unescape(str(value))
    text = re.sub(r"<\s*(br|/p|/div|/li|/tr)\s*/?>", "\n", text, flags=re.I)
    text = html.unescape(_TAG.sub("", text))
    lines = [_SPACE.sub(" ", ln).strip() for ln in text.replace("\r", "\n").split("\n")]
    text = "\n".join(ln for ln in lines if ln)
    return text or None


def parse_date(value) -> date | None:
    """'2026-12-01 00:00:00.0', '2026.12.1' 같은 표기에서 날짜만 읽는다."""
    if not value:
        return None
    m = _DATE.search(str(value))
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def last_date(value) -> date | None:
    """글 안에 연도가 있는 날짜가 여러 개면 마지막 것을 읽는다. 연도가 없으면 추정하지 않는다."""
    found = None
    for m in _DATE.finditer(str(value or "")):
        try:
            found = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            continue
    return found


def _org_word(word: str) -> bool:
    """기관·부서 이름으로 볼 낱말인가. 세 글자 이하는 사람 이름과 가를 수 없어 '과·팀·처·청'으로 끝날 때만 남긴다."""
    if _JOB.search(word) and len(word) <= 8:          # '과장', '홍길동주무관', '책임컨설턴트'
        return False
    if len(word) >= 5:
        return True
    return len(word) >= 3 and word[-1] in "과팀처청" or word.endswith(("센터", "재단", "본부", "공단", "공사"))


def org_phone(value) -> str | None:
    """문의처는 기관·부서 이름과 전화번호만 싣는다. 휴대전화나 이메일이 섞여 있으면 싣지 않는다.

    '기획팀 홍길동 대리/02-123-4567' → '기획팀 02-123-4567'. 담당자 이름을 골라 지우는 방식은 빠지는 꼴이 계속 나와,
    남길 것만 고르는 방식으로 바꿨다 (2026-12-05). 네 글자 이하의 기관 이름이 함께 빠지는 것은 감수한다.
    """
    text = clean(value)
    if not text or personal(text):
        return None
    kept, at = [], 0
    for m in _PHONE.finditer(text):
        kept += [w for w in _WORD.findall(text[at:m.start()]) if _org_word(w)]
        kept.append(m.group())
        at = m.end()
    if not any(_PHONE.fullmatch(k) for k in kept):
        return None                                   # 전화번호가 없으면 문의처로 쓸 것이 없다
    return " ".join(kept)


def coords(lat, lng) -> tuple[float, float] | None:
    try:
        la, ln = float(lat), float(lng)
    except (TypeError, ValueError):
        return None
    if LAT_RANGE[0] <= la <= LAT_RANGE[1] and LNG_RANGE[0] <= ln <= LNG_RANGE[1]:
        return la, ln
    return None


# 공공이 운영하는 곳으로 볼 수 있는 장소·기관 이름. 그 밖의 공연장·갤러리는 민간 행사(사유 공간)로 둔다.
PUBLIC_NAME = re.compile(r"국립|시립|구립|군립|도립|공립|문화회관|문화예술회관|문예회관|박물관|도서관|세종문화회관|예술의전당")

# 장소 이름 자리에 들어온 안내 문구. 장소가 아니므로 '확인되지 않음'으로 두고 지도에도 찍지 않는다.
_NO_PLACE = re.compile(r"^(본문\s*(장소\s*)?참[조고]|추후\s*(공지|안내)|(장소\s*)?미정)$")
# 자료를 올린 사람이 관리자에게 남긴 부탁. 행사 소개가 아니므로 상세 줄에서 뺀다.
_MEMO = re.compile(r"삭제해\s*주시|업로드\s*부탁|수정\s*부탁드|등록\s*부탁드")


def real_place(name) -> str | None:
    """장소 이름. '본문 장소 참조' 같은 안내 문구면 None."""
    name = clean(name)
    return None if not name or _NO_PLACE.match(name) else name


def clock_text(start, end) -> str | None:
    """'10:00~18:00'. 값이 없다는 뜻으로 양쪽이 모두 00:00 이면 None."""
    a, b = clean(start), clean(end)
    if not a or not b or (a in ("00:00", "0:00") and b in ("00:00", "0:00")):
        return None
    return f"{a}~{b}"


def place_draft(region_id: str, name: str | None, lat, lng, coord_source: str) -> dict | None:
    """공공 API 가 준 좌표로 장소 사전의 한 행을 만든다. 좌표가 없으면 만들지 않는다."""
    name = real_place(name)
    xy = coords(lat, lng)
    if not name or not xy:
        return None
    la, ln = round(xy[0], 6), round(xy[1], 6)
    digest = hashlib.sha1(f"{name}|{la:.5f}|{ln:.5f}".encode()).hexdigest()[:12]
    return {"id": f"p-{digest}", "region_id": region_id, "name": name,
            "lat": la, "lng": ln, "coord_source": coord_source}


def detail_lines(parts: list[tuple[str, str | None]]) -> list[dict]:
    """API 가 준 소개 문구를 그대로 나누어 싣는다. 최대 7줄. 고쳐 쓰지 않는다."""
    out: list[dict] = []
    for kind, text in parts:
        for line in (clean(text) or "").split("\n"):
            line = line.strip()
            if len(line) < 2 or len(out) >= MAX_DETAIL_LINES or personal(line) or _MEMO.search(line):
                continue
            if len(line) > MAX_LINE_CHARS:
                line = line[:MAX_LINE_CHARS].rstrip() + "…"
            out.append({"ord": len(out) + 1, "kind": kind, "sentence": line, "quote": line})
    return out


def usable_link(*candidates) -> str | None:
    """원문 링크로 쓸 첫 주소. 예매처·SNS 처럼 출처로 쓰지 않는 누리집(blocked_domains.txt)의 주소는 건너뛴다."""
    from urllib.parse import urlsplit

    lines = (config.SEED_DIR / "blocked_domains.txt").read_text(encoding="utf-8").splitlines()
    blocked = [ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")]
    for url in candidates:
        url = (url or "").strip()
        host = (urlsplit(url).hostname or "").removeprefix("www.")      # 포트(:469)가 붙어 와도 같은 누리집이다
        if url.startswith("http") and host and not any(host == d or host.endswith("." + d) for d in blocked):
            return url
    return None


_MOBILE_ANY = _MOBILE
TEXT_COLUMNS = ("time_text", "place_text", "organizer", "target_text", "cost_text", "apply_method")


def drop_known(drafts: list[dict], items: list[dict], source_id: str) -> list[dict]:
    """다른 출처에 이미 있는 같은 행사(같은 지역, 이름이 같고 기간이 겹침)를 뺀다. items 는 DB 의 진행·예정 항목."""
    from collector.pipeline import candidates as cd

    by_region: dict[str, list[dict]] = {}
    for i in items:
        # '공지 확인불가' 항목과 겹치는 것은 빼지 않는다: 공공 API 등록분이 들어와야 공지확인으로 올라간다.
        if i["source_id"] != source_id and i.get("verify_level", "confirmed") == "confirmed":
            by_region.setdefault(i["region_id"], []).append(i)
    return [d for d in drafts if not any(
        cd.same_name(i["title"], d["title"])
        and cd.overlaps(str(d["start_date"]), str(d["end_date"]), i["start_date"], i["end_date"])
        for i in by_region.get(d["region_id"], []))]


def body_hash(row: dict) -> tuple[str, str]:
    """행의 정규 표기와 그 해시."""
    text = json.dumps(row, ensure_ascii=False, sort_keys=True)
    return text, hashlib.sha256(text.encode()).hexdigest()


def finish(draft: dict, *, today: date) -> dict:
    """빈 값 표시, 만료 여부를 채워 초안을 마무리한다. 글자 칸에 섞인 휴대전화 번호는 가린다."""
    for column in TEXT_COLUMNS:
        if draft.get(column) and _MOBILE_ANY.search(draft[column]):
            draft[column] = _MOBILE_ANY.sub("(개인 연락처 생략)", draft[column])
    draft["unknown_fields"] = [f for f in CHECK_UNKNOWN if not draft.get(f)]
    ended = draft.get("end_date") and draft["end_date"] < today
    closed = (draft.get("category") == "benefit" and draft.get("apply_end")
              and draft["apply_end"] < today)
    draft["state"] = "expired" if (ended or closed) else "active"
    return draft
