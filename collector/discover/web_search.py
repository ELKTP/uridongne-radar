"""웹 검색 탐색의 연결부: Claude API 에 붙은 웹 검색 도구 (docs/04 5장, 2026-12-02 결정).

검색은 주소를 찾는 데만 쓴다. 검색 요약문이나 모델의 글은 값의 근거로 쓰지 않는다.
값은 작업(jobs/discover_web.py)이 그 주소의 원문을 다시 가져와 추출한다.
"""

from __future__ import annotations

from datetime import date

from collector.common import config, db, llm
from collector.pipeline.mentions import normalize_url

KIND = "search-discover"
USD_PER_SEARCH = 0.01      # 검색 1,000회당 10달러 (2026-12-02 공식 가격표에서 확인). 토큰 값은 따로 든다
DEFAULT_CAP = 3000         # 월 검색 횟수 상한 (CAP_SEARCH_MONTHLY)


def blocked_domains() -> list[str]:
    lines = (config.SEED_DIR / "blocked_domains.txt").read_text(encoding="utf-8").splitlines()
    return [ln.strip() for ln in lines if ln.strip() and not ln.startswith("#")]


def tool() -> dict:
    """검색 도구 정의. 호출 1번에 검색 1회만, 쓰지 않는 누리집은 검색에서부터 뺀다."""
    return {"type": "web_search_20250305", "name": "web_search", "max_uses": 1,
            "blocked_domains": blocked_domains(),
            "user_location": {"type": "approximate", "city": "Seoul", "country": "KR",
                              "timezone": "Asia/Seoul"}}


class SearchCapReached(Exception):
    """월 검색 상한에 닿았다."""


def queries(spot_name: str, today: date) -> list[str]:
    """spot 하나의 검색어 묶음. 지난 연도의 글이 섞이지 않게 연도와 월을 넣는다."""
    when = f"{today.year}년 {today.month}월"
    return [f"{spot_name} {when} 행사", f"{spot_name} {when} 팝업 플리마켓",
            f"{spot_name} {when} 축제 공연 전시"]


def used_this_month() -> int:
    rows = db.select_all("usage_log", "count", month=f"{config.today_kst():%Y-%m}", channel="search")
    return sum(int(r["count"]) for r in rows)


def cap() -> int:
    return int(config.optional("CAP_SEARCH_MONTHLY", str(DEFAULT_CAP)))


def pick_urls(reply: llm.Reply) -> tuple[list[dict], list[str]]:
    """(쓸 주소 목록, 검색이 돌려준 모든 주소).

    모델이 고른 주소 가운데 검색 도구가 실제로 돌려준 주소만 쓴다. 지어낸 주소는 여기서 걸러진다.
    """
    found: dict[str, dict] = {}
    for block in reply.blocks:
        if block.type != "web_search_tool_result" or not isinstance(block.content, list):
            continue
        for r in block.content:
            found.setdefault(normalize_url(r.url), {"url": r.url, "title": r.title})
    data = llm.parse_json(reply.text) or {}
    picked, seen = [], set()
    for r in data.get("results") or []:
        key = normalize_url(str((r or {}).get("url") or "")) if isinstance(r, dict) else ""
        if key in found and key not in seen:
            seen.add(key)
            picked.append({"url": key, "title": found[key]["title"]})
    return picked, list(found)


def search(query: str, spot_label: str, today: date, days: int = 60) -> tuple[list[dict], list[str], float]:
    """검색어 하나를 1회 실행한다. (쓸 주소, 검색이 돌려준 모든 주소, 추정 비용)"""
    used, limit = used_this_month(), cap()
    if used >= limit:
        raise SearchCapReached(f"이번 달 검색 {used}회가 상한 {limit}회에 닿았다")
    system, template = llm.load_prompt(KIND)
    end = date.fromordinal(today.toordinal() + days)
    user = llm.fill(template, {"검색어": query, "spot 이름과 별칭": spot_label,
                               "오늘": today.isoformat(), "오늘 + 60일": end.isoformat()})
    reply = llm.call(KIND, "light", system, user, tools=[tool()])
    if reply.searches:
        db.client().table("usage_log").insert({
            "month": f"{config.today_kst():%Y-%m}", "channel": "search", "kind": "web_search",
            "count": reply.searches, "est_usd": round(reply.searches * USD_PER_SEARCH, 6),
        }).execute()
    picked, total = pick_urls(reply)
    return picked, total, reply.usd + reply.searches * USD_PER_SEARCH
