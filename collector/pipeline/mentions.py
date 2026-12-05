"""언급 추출의 검사 (prompts/runtime/extract-mention.md 의 '코드가 하는 검사').

모델의 답에서 근거 구절이 원문에 글자 그대로 있는 값만 남기고,
독립 출처로 세지 않을 사유(docs/04 7.2)를 규칙으로 붙인다. 판정은 judge.py 가 한다.
"""

from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

from collector.pipeline.extract import squash

FIELDS = ("title", "start_date", "end_date", "place_text", "organizer_hint", "official_link_hint")
MAX_TEXT = 12000
# 한 호스트에 여러 사람이 쓰는 곳. 주소의 첫 마디까지를 작성 주체로 본다.
MULTI_AUTHOR = {"blog.naver.com", "m.blog.naver.com", "brunch.co.kr", "post.naver.com",
                "cafe.naver.com", "velog.io", "medium.com", "x.com", "www.instagram.com"}
_TRACKING = re.compile(r"^(utm_|fbclid|gclid|igshid|ref$|from$)")
_DROP = re.compile(r"<(script|style|noscript|svg|nav|footer|header|form|iframe)\b.*?</\1\s*>", re.S | re.I)
_TAG = re.compile(r"<[^>]+>")


def normalize_url(url: str) -> str:
    """같은 글을 같은 주소로 본다: 추적용 꼬리표와 # 뒤를 뗀다."""
    p = urlsplit(url.strip())
    query = urlencode([(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                       if not _TRACKING.match(k)])
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path or "/", query, ""))


def host_of(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.")


def is_press(url: str, press_domains: set[str]) -> bool:
    host = host_of(url)
    return any(host == d or host.endswith("." + d) for d in press_domains)


def author_hash(url: str) -> str:
    """작성 주체의 식별값. 계정명 자체는 남기지 않고 해시만 남긴다."""
    p = urlsplit(url)
    key = p.netloc.lower()
    if key in MULTI_AUTHOR or key.removeprefix("www.") in MULTI_AUTHOR:
        key += "/" + (p.path.strip("/").split("/") or [""])[0]
    return hashlib.sha256(key.encode()).hexdigest()[:32]


def page_text(markup: str) -> str:
    """HTML 에서 읽을 글만 남긴다. 저장하지 않고 추출과 해시에만 쓴다."""
    body = _DROP.sub(" ", markup)
    body = re.sub(r"<\s*(br|/p|/div|/li|/tr|/h\d)\s*/?>", "\n", body, flags=re.I)
    text = html.unescape(_TAG.sub(" ", body))
    lines = [" ".join(ln.split()) for ln in text.split("\n")]
    return "\n".join(ln for ln in lines if ln)[:MAX_TEXT]


def simhash(text: str) -> str:
    """유사도 지문(64비트). 문장이 거의 같은 글은 지문도 거의 같다."""
    flat = squash(text)
    weights = [0] * 64
    for i in range(max(len(flat) - 2, 1)):
        h = int.from_bytes(hashlib.blake2b(flat[i:i + 3].encode(), digest_size=8).digest(), "big")
        for bit in range(64):
            weights[bit] += 1 if h >> bit & 1 else -1
    return f"{sum(1 << b for b in range(64) if weights[b] > 0):016x}"


@dataclass
class Event:
    values: dict[str, str] = field(default_factory=dict)
    exclude_reason: str | None = None
    rally: bool = False


def _date(value) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def check_mention(data: dict | None, text: str, *, today: date) -> list[Event] | None:
    """글 한 건의 답을 검사한다. 양식이 깨졌으면 None, 행사가 없으면 빈 목록."""
    if data is None or not isinstance(data.get("events"), list):
        return None
    flat = squash(text)
    flags = data.get("flags") if isinstance(data.get("flags"), dict) else {}
    out = []
    for raw in data["events"]:
        if not isinstance(raw, dict):
            continue
        ev = Event(rally=flags.get("looks_like_rally") is True)
        for name in FIELDS:
            cell = raw.get(name) if isinstance(raw.get(name), dict) else {}
            value, quote = cell.get("value"), squash(cell.get("quote"))
            if value in (None, "") or cell.get("year_missing") or len(quote) < 2 or quote not in flat:
                continue
            if name.endswith("_date") and not _date(value):
                continue
            ev.values[name] = str(value).strip()
        if "title" not in ev.values:
            continue                            # 무엇의 언급인지 알 수 없으면 버린다
        start = _date(ev.values.get("start_date", ""))
        last = _date(ev.values.get("end_date", "")) or start
        if ev.rally:
            ev.exclude_reason = "집회 성격으로 보임 (사람 확인)"
        elif flags.get("asks_money_or_personal_info") is True:
            ev.exclude_reason = "금전이나 개인정보를 요구함"
        elif flags.get("hearsay") is True:
            ev.exclude_reason = "남의 말을 옮기기만 한 글"
        elif flags.get("past_event_review") is True or (last and last < today):
            ev.exclude_reason = "지난 행사"
        elif not start or "place_text" not in ev.values:
            ev.exclude_reason = "날짜나 장소가 없음"
        out.append(ev)
    return out
