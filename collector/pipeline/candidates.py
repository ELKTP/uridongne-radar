"""후보(민간 행사 등, 공지를 아직 찾지 못한 행사)의 묶기와 대조 (docs/04 6장).

같은 행사인지는 규칙으로만 가린다: 같은 spot, 같은 시작일, 이름이 같거나 한쪽이 다른 쪽을 포함.
언급의 글 제목은 mention 표에 칸이 없어 후보의 trace_log 에 {"title": ...} 로 남긴다(원문 표기 그대로).
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from difflib import SequenceMatcher

from collector.common import db
from collector.pipeline import mentions as mt
from collector.pipeline.extract import squash

SAME_RATIO = 0.75          # 이름이 이만큼 비슷하면 같은 행사로 본다
NEAR_BITS = 3              # 유사도 지문이 이만큼만 다르면 같은 글(재게시·같은 보도자료)로 본다
_BRACKET = re.compile(r"\[[^\]]*\]|\([^)]*\)|<[^>]*>|〈[^〉]*〉|《[^》]*》")
_NOISE = re.compile(r"20\d\d년?|제\d+회|[^0-9a-z가-힣]")


def core_name(title: str) -> str:
    """이름에서 연도, 회차, 괄호 안의 부제, 기호를 뗀다. '[서울시] 2026 광화문 마켓' → '광화문마켓'."""
    flat = squash(title).lower()
    core = _NOISE.sub("", _BRACKET.sub("", flat))
    return core if len(core) >= 2 else _NOISE.sub("", flat)


def same_name(a: str, b: str) -> bool:
    x, y = sorted((core_name(a), core_name(b)), key=len)
    if not x:
        return False
    return x == y or (len(x) >= 4 and x in y) or SequenceMatcher(None, x, y).ratio() >= SAME_RATIO


def overlaps(a_start, a_end, b_start, b_end) -> bool:
    """두 기간이 하루라도 겹치는가. 종료일이 없으면 시작일 하루로 본다. 날짜는 'YYYY-MM-DD' 글자."""
    if not a_start or not b_start:
        return False
    return a_start <= (b_end or b_start) and b_start <= (a_end or a_start)


def cluster_keys(rows: list[dict]) -> dict[str, str]:
    """언급 id → 독립 출처 묶음 값 (docs/04 6.2).

    작성 주체가 같거나 지문이 거의 같은 글(재게시·같은 보도자료)은 한 묶음이다.
    """
    rows = sorted(rows, key=lambda m: (m["created_at"], m["id"]))
    head = {m["id"]: m["id"] for m in rows}

    def root(x: str) -> str:
        while head[x] != x:
            x = head[x]
        return x

    for i, a in enumerate(rows):
        for b in rows[:i]:
            same_author = a.get("author_hash") and a["author_hash"] == b.get("author_hash")
            near = a.get("simhash") and b.get("simhash") and \
                bin(int(a["simhash"], 16) ^ int(b["simhash"], 16)).count("1") <= NEAR_BITS
            if same_author or near:
                head[root(a["id"])] = root(b["id"])
    return {m["id"]: root(m["id"]) for m in rows}


def merged_into(cand: dict) -> str | None:
    return next((e["merged_into"] for e in cand.get("trace_log") or [] if "merged_into" in e), None)


def noted(cand: dict, key: str):
    """trace_log 에 적어 둔 값 가운데 가장 나중 것."""
    return next((e[key] for e in reversed(cand.get("trace_log") or []) if key in e), None)


def best_title(cand: dict) -> str:
    """언급들이 가장 많이 쓴 표기. 적어 둔 제목이 없으면 묶을 때 쓴 이름."""
    titles = [e["title"] for e in cand.get("trace_log") or [] if e.get("title")]
    if not titles:
        return cand["name_norm"]
    top = Counter(core_name(t) for t in titles).most_common(1)[0][0]
    return next(t for t in titles if core_name(t) == top)


def find(cands: list[dict], spot_id: str, title: str, start_date: str | None) -> dict | None:
    for c in cands:
        if c["spot_id"] == spot_id and c["start_date"] == start_date and not merged_into(c) \
                and same_name(c["name_norm"], title):
            return c
    return None


def add_mention(spot: dict, url: str, values: dict, *, cands: list[dict], channel: str,
                body_key: str, simhash: str | None, is_press: bool,
                exclude_reason: str | None) -> dict | None:
    """언급 1건을 저장한다. 셀 수 있는 언급이면 후보에 묶고 그 후보를 돌려준다."""
    table = db.client().table
    cand = None
    if not exclude_reason:
        cand = find(cands, spot["id"], values["title"], values.get("start_date"))
        note = {"title": values["title"], "url": url, "end_date": values.get("end_date")}
        if cand:
            cand["trace_log"] = [*(cand.get("trace_log") or []), note]
            table("candidate").update({"trace_log": cand["trace_log"]}).eq("id", cand["id"]).execute()
        else:
            cand = table("candidate").insert({
                "region_id": spot["region_id"], "name_norm": squash(values["title"]).lower(),
                "start_date": values.get("start_date"), "end_date": values.get("end_date"),
                "place_text": values.get("place_text"), "spot_id": spot["id"],
                "trace_log": [note]}).execute().data[0]
            cands.append(cand)
    table("mention").upsert({
        "channel": channel, "url": url, "author_hash": mt.author_hash(url),
        "body_hash": hashlib.sha256((body_key + "#" + values["title"]).encode()).hexdigest(),
        "simhash": simhash, "event_date": values.get("start_date"),
        "place_text": values.get("place_text"), "is_press": is_press,
        "candidate_id": cand["id"] if cand else None, "exclude_reason": exclude_reason,
    }, on_conflict="channel,url,body_hash", ignore_duplicates=True).execute()
    return cand


def open_candidates() -> list[dict]:
    """새 언급을 묶어 볼 후보 전부. 다른 후보에 합쳐진 것만 뺀다."""
    return [c for c in db.select_all("candidate", "*") if not merged_into(c)]
