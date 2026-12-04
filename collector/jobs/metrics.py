"""지표 집계 (무료, DB 만 읽고 씀). 서비스 안내 화면에 공개된다 (docs/05 11장, docs/06 4장).

    python -m collector.jobs.metrics --dry-run     계산만 하고 저장하지 않는다
    python -m collector.jobs.metrics

하루에 한 번 돈다. 같은 날 다시 돌리면 그날의 값을 고쳐 쓴다.
관심 장소의 등록자 수(spot.registrant_count)도 여기서 맞춘다. 누가 등록했는지는 어디에도 내지 않는다.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from datetime import datetime, timedelta

from collector.common import config, db

FRESH_HOURS = 48           # 이 시간 안에 성공했으면 '주기대로 수행됨'으로 본다 (매일 도는 채널 기준)
AUTO_PATHS = ("api", "feed", "crawl", "inbox")


def fresh(stamp: str | None, now: datetime) -> bool:
    return bool(stamp) and now - datetime.fromisoformat(stamp) <= timedelta(hours=FRESH_HOURS)


def on_time(spot: dict, now: datetime) -> bool:
    """등급의 주기(상 1일, 중 2일, 하 7일)에 하루의 여유를 더한 시간 안에 탐색됐는가."""
    days = {"상": 1, "중": 2, "하": 7}.get(spot.get("grade"), 7) + 1
    stamp = spot.get("last_discovered_at")
    return bool(stamp) and now - datetime.fromisoformat(stamp) <= timedelta(days=days)


def compute(sources: list[dict], spots: list[dict], tasks: list[dict], items: list[dict],
            now: datetime) -> dict[str, tuple[float, dict | list | None]]:
    """지표 이름 → (값, 덧붙일 내용)."""
    auto = [s for s in sources if s["path_now"] in AUTO_PATHS]
    # 탐색 대상인 spot 만 센다: 문화시설 목록에서 온 곳(kc-)은 고른 사람이 있을 때만 탐색한다.
    active = [s for s in spots if s["status"] == "active"
              and (not s["id"].startswith("kc-") or s.get("registrant_count", 0) > 0)]
    live = [i for i in items if i["state"] in ("active", "changed")]
    open_tasks = [t for t in tasks if t["status"] == "open"]
    channels = [{"org": s["org"], "name": s["name"], "path": s["path_now"],
                 "last": (s.get("last_success_at") or s.get("last_checked_at") or "")[:10] or None}
                for s in sorted(sources, key=lambda s: (s["group_name"], s["org"], s["name"]))]
    return {
        "path_rate": (sum(1 for s in sources if s.get("paths")) / len(sources) if sources else 0.0,
                      {"total": len(sources), "by_path": dict(Counter(s["path_now"] for s in sources))}),
        "uptime_channels": (sum(fresh(s.get("last_success_at"), now) for s in auto) / len(auto) if auto else 0.0,
                            {"total": len(auto), "ok": sum(fresh(s.get("last_success_at"), now) for s in auto)}),
        "uptime_spots": (sum(on_time(s, now) for s in active) / len(active) if active else 0.0,
                         {"total": len(active), "ok": sum(on_time(s, now) for s in active)}),
        "review_open": (len(open_tasks), dict(Counter(t["kind"] for t in open_tasks))),
        "items_live": (len(live), {"unconfirmed": sum(i["verify_level"] == "unconfirmed" for i in live),
                                   "events": sum(i["category"] != "benefit" for i in live)}),
        "channels": (len(channels), channels),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    config.load_env()
    now, table = config.now_kst(), db.client().table
    spots = db.select_all("spot", "id,status,grade,last_discovered_at,registrant_count")
    result = compute(db.select_all("source", "group_name,org,name,paths,path_now,last_success_at,last_checked_at"),
                     spots, db.select_all("review_task", "kind,status"),
                     db.select_all("item", "state,verify_level,category"), now)
    for name, (value, detail) in result.items():
        print(f"  {name}: {value:.3g}" + (f"  {detail}" if name != "channels" else ""))
    counts = Counter(r["spot_id"] for r in db.select_all("user_spot", "spot_id"))
    changed = [(s["id"], counts.get(s["id"], 0)) for s in spots if s["registrant_count"] != counts.get(s["id"], 0)]
    print(f"  관심 장소 등록자 수가 바뀐 spot {len(changed)}곳")
    if args.dry_run:
        return 0
    day = config.today_kst().isoformat()
    table("metric_daily").upsert([{"day": day, "name": n, "value": v, "detail": d}
                                  for n, (v, d) in result.items()], on_conflict="day,name").execute()
    for spot_id, n in changed:
        table("spot").update({"registrant_count": n}).eq("id", spot_id).execute()
    print("저장함:", day)
    return 0


if __name__ == "__main__":
    sys.exit(main())
