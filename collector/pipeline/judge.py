"""판정 규칙 (docs/04-수집-판정.md 6.2, 7장).

확인 수준은 이 규칙 코드가 정한다. LLM 을 부르지 않는다.
제안값(독립 출처 3건, 언론 포함 시 2건, 보류 7일)은 아래 상수 한 곳에 둔다.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum

THRESHOLD = 3             # 독립 출처 기준
THRESHOLD_WITH_PRESS = 2  # 언론 기사가 1건 이상 포함될 때
HOLD_DAYS = 7             # 보류 기간

# 몇 건이든 합쳐서 1건으로 세는 채널
MERGED_CHANNELS = {"instagram_hashtag", "user_report"}


class Verdict(str, Enum):
    CONFIRMED = "confirmed"        # 공지확인
    UNCONFIRMED = "unconfirmed"    # 공지 확인불가 (데이터에 포함)
    HOLD = "hold"                  # 보류
    EXCLUDED = "excluded"          # 제외
    NEEDS_REVIEW = "needs_review"  # 사람 확인


@dataclass(frozen=True)
class Mention:
    id: str
    channel: str                     # web_search, press_feed, user_report, instagram_hashtag, x ...
    author_key: str | None = None    # 작성 주체 식별값(해시). 모르면 None
    cluster_key: str | None = None   # 본문 유사도 지문으로 묶은 값. 재게시·같은 보도자료는 같은 값
    is_press: bool = False
    event_date: date | None = None
    place_key: str | None = None     # 정규화한 장소
    exclude_reason: str | None = None  # 7.2 제외 규칙에 해당하면 그 사유


@dataclass(frozen=True)
class Judgement:
    verdict: Verdict
    independent_count: int           # 날짜·장소가 일치하는 독립 출처 수
    has_press: bool
    agreed_date: date | None
    agreed_place: str | None
    hold_until: date | None
    reason: str


def _independent_key(m: Mention) -> str:
    """같은 값이면 한 출처로 센다."""
    if m.channel in MERGED_CHANNELS:
        return f"channel:{m.channel}"
    if m.cluster_key:
        return f"cluster:{m.cluster_key}"
    if m.author_key:
        return f"author:{m.author_key}"
    return f"mention:{m.id}"


def usable(m: Mention) -> bool:
    """독립 출처로 셀 수 있는 언급인지 (7.2)."""
    return m.exclude_reason is None and m.event_date is not None and bool(m.place_key)


def judge(
    mentions: list[Mention],
    *,
    today: date,
    official_notice_found: bool = False,
    rally_suspect: bool = False,
    hold_started: date | None = None,
) -> Judgement:
    """후보 하나의 확인 수준을 정한다.

    hold_started: 이 후보가 처음 '보류'가 된 날. 처음 판정이면 None.
    """
    if rally_suspect:
        # 집회 성격으로 보이는 후보는 자동으로 싣지 않는다 (공지가 있어도).
        return Judgement(Verdict.NEEDS_REVIEW, 0, False, None, None, None, "집회 여부 확인 필요")
    if official_notice_found:
        return Judgement(Verdict.CONFIRMED, 0, False, None, None, None, "주최 측 공지 확인")

    valid = [m for m in mentions if usable(m)]
    if not valid:
        return Judgement(Verdict.EXCLUDED, 0, False, None, None, None, "셀 수 있는 언급이 없음")

    # 출처 묶음마다 (날짜, 장소) 한 표. 한 묶음 안에서 엇갈리면 그 묶음의 다수값을 쓴다.
    groups: dict[str, list[Mention]] = {}
    for m in valid:
        groups.setdefault(_independent_key(m), []).append(m)

    votes: dict[str, tuple[date, str]] = {}
    for key, ms in groups.items():
        votes[key] = Counter((m.event_date, m.place_key) for m in ms).most_common(1)[0][0]

    (agreed_date, agreed_place), count = Counter(votes.values()).most_common(1)[0]
    agreeing = [k for k, v in votes.items() if v == (agreed_date, agreed_place)]
    has_press = any(m.is_press for k in agreeing for m in groups[k])
    threshold = THRESHOLD_WITH_PRESS if has_press else THRESHOLD

    if count >= threshold:
        return Judgement(Verdict.UNCONFIRMED, count, has_press, agreed_date, agreed_place, None,
                         f"독립 출처 {count}건, 날짜·장소 일치")

    if count == threshold - 1:
        start = hold_started or today
        hold_until = min(start + timedelta(days=HOLD_DAYS), agreed_date)
        if today > hold_until:
            return Judgement(Verdict.EXCLUDED, count, has_press, agreed_date, agreed_place, None,
                             "보류 기한 안에 기준을 채우지 못함")
        return Judgement(Verdict.HOLD, count, has_press, agreed_date, agreed_place, hold_until,
                         "독립 출처가 기준에 1건 모자람")

    return Judgement(Verdict.EXCLUDED, count, has_press, agreed_date, agreed_place, None,
                     f"독립 출처 {count}건으로 기준 미달")
