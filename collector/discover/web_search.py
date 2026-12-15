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
DEFAULT_CAP = 5000         # 월 검색 횟수 상한 (CAP_SEARCH_MONTHLY)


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


QUERY_WORDS = ("행사", "팝업 플리마켓", "축제 공연 전시")     # 검색어의 종류. 성과 기록의 이름으로도 쓴다
BULK = ("kc-", "ta-", "pl-")                                # 공공 목록·행사 장소에서 한꺼번에 넣은 spot 의 id 앞머리
GRADE_DAYS = {"상": 1, "중": 2, "하": 7}                    # 등급별 탐색 주기: 매일, 주 3회쯤, 주 1회
EMPTY_STREAK, REST_DAYS = 3, 7                              # 3번 연속 새 주소가 없던 검색어는 7일에 한 번만


def queries(spot_name: str, today: date) -> list[str]:
    """spot 하나의 검색어 묶음. 지난 연도의 글이 섞이지 않게 연도와 월을 넣는다."""
    when = f"{today.year}년 {today.month}월"
    return [f"{spot_name} {when} {words}" for words in QUERY_WORDS]


def explored(spot: dict) -> bool:
    """정기 탐색 대상인가. 한꺼번에 넣은 곳(문화시설 kc-, 관광지 ta-, 행사 장소 pl-)은 수천 곳이라, 관심 장소로 고른 사람이 있거나
    운영자가 등급을 올린 곳(상·중)만 탐색한다. 그 밖의 spot 은 모두 탐색한다."""
    return (not spot["id"].startswith(BULK) or (spot.get("registrant_count") or 0) > 0
            or spot.get("grade") in ("상", "중"))


def in_order(spots: list[dict], limit: int = 0) -> list[dict]:
    """탐색할 순서. 등급이 높은 곳, 관심 장소로 등록한 사람이 많은 곳, 탐색한 지 오래된 곳부터.
    limit 이 있으면 그만큼만 고른다 (남은 곳은 차례가 그대로라 다음 실행에서 이어진다)."""
    ordered = sorted(spots, key=lambda s: ("상중하".index(s["grade"]), -(s.get("registrant_count") or 0),
                                           s.get("last_discovered_at") or "", s["id"]))
    return ordered[:limit] if limit else ordered


def spot_due(grade: str, last: date | None, today: date) -> bool:
    """이 등급의 spot 을 오늘 탐색할 차례인가."""
    return last is None or (today - last).days >= GRADE_DAYS.get(grade, 7)


def query_due(stat: dict | None, today: date) -> bool:
    """이 검색어를 오늘 돌릴 차례인가. 계속 빈손이던 검색어는 쉬었다가 돌린다."""
    if not stat or stat["empty_streak"] < EMPTY_STREAK:
        return True
    return (today - date.fromisoformat(stat["last_run_on"])).days >= REST_DAYS


def load_stats() -> dict[tuple[str, str], dict] | None:
    """검색어별 성과 기록. 표가 아직 없으면(0003 을 적용하기 전) None: 모든 검색어를 돌린다."""
    try:
        return {(r["spot_id"], r["query_key"]): r for r in db.select_all("search_query_stat", "*")}
    except Exception:
        return None


def save_stat(stats: dict | None, spot_id: str, key: str, fresh: int, today: date) -> None:
    if stats is None:
        return
    old = stats.get((spot_id, key)) or {"runs": 0, "new_urls": 0, "empty_streak": 0}
    row = {"spot_id": spot_id, "query_key": key, "last_run_on": today.isoformat(),
           "runs": old["runs"] + 1, "new_urls": old["new_urls"] + fresh,
           "empty_streak": 0 if fresh else old["empty_streak"] + 1}
    stats[(spot_id, key)] = row
    db.upsert("search_query_stat", [row], "spot_id,query_key")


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
