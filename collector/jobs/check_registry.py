"""감시 목록 점검: 모든 채널에 수집 경로가 지정됐는지(지정률 100%) 확인한다.

실행: python -m collector.jobs.check_registry
외부 요청을 하지 않는다. 시드 파일만 읽는다.
"""

from __future__ import annotations

import sys
from collections import Counter

import yaml

from collector.common.config import SEED_DIR

PATHS = {"api", "feed", "crawl", "inbox", "manual", "request"}
ENVS = {"pc", "actions", "human"}
REQUIRED = ("id", "group", "org", "name", "path", "path_now", "cadence", "env")


def check() -> tuple[list[str], dict]:
    data = yaml.safe_load((SEED_DIR / "registry.yaml").read_text(encoding="utf-8"))
    sources = data["sources"]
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

    assigned = sum(1 for s in sources if s.get("path"))
    summary = {
        "total": len(sources),
        "assigned": assigned,
        "rate": assigned / len(sources) if sources else 0.0,
        "path_now": dict(Counter(s.get("path_now") for s in sources)),
    }
    return problems, summary


def main() -> int:
    problems, summary = check()
    print(f"채널 {summary['total']}곳 중 수집 경로 지정 {summary['assigned']}곳 "
          f"(지정률 {summary['rate']:.0%})")
    print("지금 운영하는 경로:", ", ".join(f"{k} {v}" for k, v in sorted(summary["path_now"].items())))
    for p in problems:
        print("문제:", p)
    return 1 if problems or summary["rate"] < 1.0 else 0


if __name__ == "__main__":
    sys.exit(main())
