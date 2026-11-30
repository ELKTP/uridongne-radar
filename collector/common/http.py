"""요청 도구. 모든 외부 요청은 이 모듈을 거친다 (.claude/rules/collector.md).

맡는 일
- User-Agent 에 수집기 이름과 연락처를 밝힌다.
- 누리집(kind="web")은 robots.txt 를 확인해 따른다. 확인되지 않으면 요청하지 않는다.
- 호스트마다 요청 간격을 3초 이상 둔다. 동시에 여러 요청을 보내지 않는다.
- 차단 응답(403, 429)을 받으면 그 호스트의 요청을 멈춘다. 다시 시도하거나 우회하지 않는다.
- 모든 요청의 시각, 주소, 응답 코드를 기록한다. 주소 안의 인증키는 가려서 남긴다.
"""

from __future__ import annotations

import re
import json
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from collector.common import config

MIN_INTERVAL_SEC = 3.0
BLOCK_CODES = {403, 429}
LOG_FILE = config.ROOT / "tmp" / "fetch_log.jsonl"   # DB 에 넣기 전의 임시 기록 (git 제외)


class RobotsDisallowed(Exception):
    """robots.txt 가 불허했거나 확인하지 못했다. manual·request 경로로 돌린다."""


class HostBlocked(Exception):
    """차단 응답을 받았다. 이 호스트의 수집을 멈추고 사람 확인 과제를 만든다."""


class Fetcher:
    def __init__(self, source_id: str | None = None, secrets: list[str] | None = None):
        name = config.require("COLLECTOR_NAME")
        contact = config.require("COLLECTOR_CONTACT")
        self.user_agent = f"{name} (+{contact})"
        self.source_id = source_id
        self.secrets = [s for s in (secrets or []) if s]
        self.client = httpx.Client(
            headers={"User-Agent": self.user_agent},
            timeout=30.0,
            follow_redirects=True,
            limits=httpx.Limits(max_connections=1),
        )
        self._last: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser | None] = {}
        self._blocked: set[str] = set()
        self.log: list[dict] = []

    # ── 내부 ──────────────────────────────────────────────────────────
    def _redact(self, text: str) -> str:
        for s in self.secrets:
            text = text.replace(s, "***")
        return text

    def _wait(self, host: str) -> None:
        last = self._last.get(host)
        if last is not None:
            gap = time.monotonic() - last
            if gap < MIN_INTERVAL_SEC:
                time.sleep(MIN_INTERVAL_SEC - gap)

    def _record(self, url: str, status: int | None) -> None:
        row = {
            "at": config.now_kst().isoformat(timespec="seconds"),
            "source_id": self.source_id,
            "url": self._redact(url),
            "status_code": status,
            "run_env": config.run_env(),
        }
        self.log.append(row)
        LOG_FILE.parent.mkdir(exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def _send(self, url: str, params: dict | None) -> httpx.Response:
        host = urlsplit(url).netloc
        if host in self._blocked:
            raise HostBlocked(host)
        self._wait(host)
        req = self.client.build_request("GET", url, params=params)
        try:
            resp = self.client.send(req)
        except httpx.HTTPError as e:
            self._last[host] = time.monotonic()
            self._record(str(req.url), None)
            raise RuntimeError(f"요청 실패: {self._redact(str(req.url))} ({type(e).__name__})") from None
        self._last[host] = time.monotonic()
        self._record(str(req.url), resp.status_code)
        if resp.status_code in BLOCK_CODES:
            self._blocked.add(host)
            raise HostBlocked(f"{host} 응답 {resp.status_code}")
        return resp

    def _robots_for(self, url: str) -> RobotFileParser | None:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            parser: RobotFileParser | None = None
            try:
                resp = self._send(origin + "/robots.txt", None)
                if resp.status_code == 200 and re.search(r"<\s*(html|div|br|p)\b", resp.text, re.I):
                    # 규칙 파일 대신 화면이 오거나 규칙이 HTML 로 깨져 있다.
                    # 읽을 수 없으니 '확인하지 못함'으로 두고 요청하지 않는다.
                    parser = None
                elif resp.status_code == 200:
                    parser = RobotFileParser()
                    parser.parse(resp.text.splitlines())
                elif resp.status_code in (404, 410):
                    parser = RobotFileParser()
                    parser.parse([])           # 파일이 없으면 제한이 없는 것으로 본다
            except HostBlocked:
                raise
            except RuntimeError:
                parser = None                  # 확인하지 못함 → 요청하지 않는다
            self._robots[origin] = parser
        return self._robots[origin]

    # ── 공개 ──────────────────────────────────────────────────────────
    def robots_status(self, url: str) -> str:
        """allowed | disallowed | unknown"""
        parser = self._robots_for(url)
        if parser is None:
            return "unknown"
        return "allowed" if parser.can_fetch(self.user_agent, url) else "disallowed"

    def get(self, url: str, params: dict | None = None, *, kind: str = "web") -> httpx.Response:
        """kind="api": 공공 Open API (인증키로 허용된 경로. robots 확인 대상이 아님)
        kind="web": 기관 누리집. robots.txt 가 허용할 때만 요청한다."""
        if kind == "web":
            status = self.robots_status(url)
            if status != "allowed":
                raise RobotsDisallowed(f"{urlsplit(url).netloc}: robots {status}")
        elif kind != "api":
            raise ValueError(kind)
        return self._send(url, params)

    def close(self) -> None:
        self.client.close()
