"""실사용 표본 받기. 주소 몇 개를 요청 도구로 받아 tests/fixtures/<채널>/ 에 저장한다.

사용: python -m collector.jobs.survey_fetch <채널 id> <저장 이름>=<주소> [...]
- robots.txt 는 항상 먼저 받아 저장한다 (규칙 확인은 요청 도구가 한다).
- 본인 PC 에서만 돌린다.
"""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from collector.common import config
from collector.common.http import Fetcher, HostBlocked, RobotsDisallowed

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    config.load_env()
    channel, pairs =sys.argv[1], [a.split("=", 1) for a in sys.argv[2:]]
    out = ROOT / "tests" / "fixtures" / channel
    out.mkdir(parents=True, exist_ok=True)
    fetcher = Fetcher(channel)
    try:
        origin = "{0.scheme}://{0.netloc}".format(urlsplit(pairs[0][1]))
        robots = out / "robots.txt"
        if not robots.exists():
            try:
                r = fetcher.get(origin + "/robots.txt", kind="api")
                print(f"robots.txt {r.status_code} {len(r.content)}B")
                if r.status_code == 200:
                    robots.write_bytes(r.content)
            except (httpx.HTTPError, HostBlocked) as e:
                print(f"robots.txt 실패: {type(e).__name__}")
        for name, url in pairs:
            print(f"{name}: robots={fetcher.robots_status(url)}", end=" ")
            try:
                r = fetcher.get(url, kind="web")
            except (RobotsDisallowed, HostBlocked, httpx.HTTPError) as e:
                print(f"실패: {type(e).__name__}")
                continue
            (out / name).write_bytes(r.content)
            print(f"{r.status_code} {len(r.content)}B {r.headers.get('content-type', '')} 최종주소={r.url}")
    finally:
        fetcher.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
