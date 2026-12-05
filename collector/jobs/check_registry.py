"""감시 목록 점검: 모든 채널에 수집 경로가 지정됐는지(지정률 100%) 확인한다.

실행: python -m collector.jobs.check_registry
외부 요청을 하지 않는다. 시드 파일만 읽는다.

시드 파일은 두 갈래다.
- registry.yaml, spots.yaml       시범 지역(종로구)의 감시 목록과 spot
- regions/<지역 id>.yaml          그 밖의 지역. 한 파일에 그 지역의 spot·등급 올림·공식 채널이 함께 있다
"""

from __future__ import annotations

import sys
from collections import Counter

import yaml

from collector.common.config import SEED_DIR

PATHS = {"api", "feed", "crawl", "inbox", "manual", "request"}
ENVS = {"pc", "actions", "human"}
GRADES = {"상", "중", "하"}
REQUIRED = ("id", "group", "org", "name", "path", "path_now", "cadence", "env")


def _read(path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def region_files() -> list[dict]:
    """지역별 시드 (regions/*.yaml). 파일마다 region, spots, promote, sources 가 있다."""
    folder = SEED_DIR / "regions"
    return [_read(p) for p in sorted(folder.glob("*.yaml"))] if folder.exists() else []


def all_sources() -> list[dict]:
    """모든 지역의 채널. 채널마다 그 지역을 'region' 으로 붙여 돌려준다."""
    files = [_read(SEED_DIR / "registry.yaml"), *region_files()]
    return [{**s, "region": f["region"]} for f in files for s in f.get("sources") or []]


def all_spots() -> list[dict]:
    """모든 지역의 spot. spot 마다 그 지역을 'region' 으로 붙여 돌려준다."""
    files = [_read(SEED_DIR / "spots.yaml"), *region_files()]
    return [{**s, "region": f["region"]} for f in files for s in f.get("spots") or []]


def all_promotes() -> list[dict]:
    """이미 있는 spot(문화시설 목록에서 온 곳 등)의 등급 올림: region, name, grade."""
    return [{**p, "region": f["region"]} for f in region_files() for p in f.get("promote") or []]


def check() -> tuple[list[str], dict]:
    sources = all_sources()
    problems: list[str] = []
    seen: set[str] = set()

    for s in sources:
        sid = s.get("id", "(id 없음)")
        if sid in seen:
            problems.append(f"{sid}: id 중복")
        seen.add(sid)
        for key in REQUIRED:
            if not s.get(key):
                problems.append(f"{sid}: {key} 없음")
        paths = s.get("path") or []
        if not set(paths) <= PATHS:
            problems.append(f"{sid}: 알 수 없는 path {paths}")
        if s.get("path_now") not in PATHS:
            problems.append(f"{sid}: 알 수 없는 path_now {s.get('path_now')}")
        if s.get("env") not in ENVS:
            problems.append(f"{sid}: 알 수 없는 env {s.get('env')}")
        # 기관 누리집에 접속하는 경로는 본인 PC 에서만 돈다.
        if s.get("path_now") in {"crawl", "feed"} and s.get("env") != "pc":
            problems.append(f"{sid}: {s.get('path_now')} 경로인데 env 가 pc 가 아님")
        # robots.txt 가 불허하거나 확인되지 않은 호스트는 자동 수집하지 않는다.
        if s.get("path_now") == "crawl" and s.get("robots_status") != "allowed":
            problems.append(f"{sid}: crawl 운영 중인데 robots_status 가 allowed 가 아님")
        # 확인하지 않은 주소를 확인한 것처럼 적지 않는다.
        if s.get("url_checked") and not s.get("url"):
            problems.append(f"{sid}: 주소가 없는데 url_checked 가 true")

    spot_ids: set[str] = set()
    for s in all_spots():
        sid = s.get("id", "(id 없음)")
        if sid in spot_ids:
            problems.append(f"spot {sid}: id 중복")
        spot_ids.add(sid)
        if not s.get("name") or s.get("grade") not in GRADES or not s.get("status"):
            problems.append(f"spot {sid}: name·grade·status 를 확인할 것")
    for p in all_promotes():
        if not p.get("name") or p.get("grade") not in GRADES:
            problems.append(f"등급 올림 {p.get('region')} {p.get('name')}: name·grade 를 확인할 것")

    assigned = sum(1 for s in sources if s.get("path"))
    summary = {
        "total": len(sources),
        "assigned": assigned,
        "rate": assigned / len(sources) if sources else 0.0,
        "path_now": dict(Counter(s.get("path_now") for s in sources)),
        "regions": dict(Counter(s["region"] for s in sources)),
    }
    return problems, summary


def main() -> int:
    problems, summary = check()
    print(f"채널 {summary['total']}곳 중 수집 경로 지정 {summary['assigned']}곳 "
          f"(지정률 {summary['rate']:.0%})")
    print("지금 운영하는 경로:", ", ".join(f"{k} {v}" for k, v in sorted(summary["path_now"].items())))
    print("지역별 채널 수:", ", ".join(f"{k} {v}" for k, v in sorted(summary["regions"].items())))
    for p in problems:
        print("문제:", p)
    return 1 if problems or summary["rate"] < 1.0 else 0


if __name__ == "__main__":
    sys.exit(main())
