"""요청 도구. 모든 외부 요청은 이 모듈을 거친다 (.claude/rules/collector.md).

맡는 일
- User-Agent 에 수집기 이름과 연락처를 밝힌다.
- 누리집(kind="web")은 robots.txt 를 확인해 따른다. 확인되지 않으면 요청하지 않는다.
- 호스트마다 요청 간격을 3초 이상 둔다. 동시에 여러 요청을 보내지 않는다.
  robots.txt 가 더 긴 간격(Crawl-delay)을 적어 두었으면 그 간격을 따른다 (최대 60초).
  수집 작업을 여러 개 함께 돌려도 지켜지게, 호스트별 잠금 파일(tmp/hostgate)로 차례를 맞춘다.
- 차단 응답(403, 429)을 받으면 그 호스트의 요청을 멈춘다. 다시 시도하거나 우회하지 않는다.
- 모든 요청의 시각, 주소, 응답 코드를 기록한다. 주소 안의 인증키는 가려서 남긴다.
  기록은 임시 파일에 쓰고, close() 에서 fetch_log 테이블에 넣는다.
- 차단된 호스트는 'blocked_host' 과제로 남긴다. 사람이 그 과제를 닫을 때까지 다음 실행에서도 열지 않는다.
- 다른 주소로 넘기는 응답(리다이렉트)은 넘어갈 때마다 위 검사를 다시 한다.
"""

from __future__ import annotations

import hashlib
import os
import re
import json
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from urllib.parse import urljoin

from collector.common import config

MIN_INTERVAL_SEC = 3.0
MAX_INTERVAL_SEC = 60.0      # Crawl-delay 가 이보다 길면 이 값으로 기다린다
MAX_REDIRECTS = 5
BLOCK_CODES = {403, 429}
LOG_FILE = config.ROOT / "tmp" / "fetch_log.jsonl"   # DB 에 넣기 전의 임시 기록 (git 제외)


GATE_DIR = config.ROOT / "tmp" / "hostgate"


class HostGate:
    """한 호스트에 한 번에 한 요청만, 앞 요청이 끝나고 3초 뒤에 나가게 한다 (같은 PC 의 모든 프로세스에 걸쳐).

    잠금 파일을 쥔 동안 기다리고 요청하므로, 다른 프로세스는 그동안 줄을 선다.
    파일에는 마지막 요청이 끝난 시각(벽시계)을 적는다.
    """

    def __init__(self, host: str, interval: float = MIN_INTERVAL_SEC):
        GATE_DIR.mkdir(parents=True, exist_ok=True)
        self.path = GATE_DIR / (hashlib.sha1(host.encode()).hexdigest()[:16] + ".lock")
        self.interval = interval
        self.file = None

    def _lock(self) -> None:
        self.file.seek(0)
        if os.name == "nt":
            import msvcrt
            while True:
                try:
                    msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
                    return
                except OSError:
                    time.sleep(0.2)
                    self.file.seek(0)
        else:
            import fcntl
            fcntl.flock(self.file.fileno(), fcntl.LOCK_EX)

    def _unlock(self) -> None:
        self.file.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(self.file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(self.file.fileno(), fcntl.LOCK_UN)

    def __enter__(self) -> "HostGate":
        self.file = open(self.path, "a+b")
        self._lock()
        self.file.seek(1)                      # 첫 바이트는 잠금 자리, 그 뒤에 시각을 적는다
        try:
            last = float(self.file.read().decode() or 0)
        except ValueError:
            last = 0.0
        gap = time.time() - last
        if gap < self.interval:                # 시계가 뒤로 가서 음수가 되면 간격을 다 기다린다
            time.sleep(self.interval - max(gap, 0.0))
        return self

    def __exit__(self, *exc) -> None:
        try:
            self.file.seek(0)
            self.file.truncate()
            self.file.write(b" " + f"{time.time():.3f}".encode())
            self.file.flush()
        finally:
            self._unlock()
            self.file.close()


class RobotsDisallowed(Exception):
    """robots.txt 가 불허했거나 확인하지 못했다. manual·request 경로로 돌린다."""


class HostBlocked(Exception):
    """차단 응답을 받았다. 이 호스트의 수집을 멈추고 사람 확인 과제를 만든다."""


_KEY_PARAM = re.compile(r"(?i)([?&](?:key|servicekey|apikey|api_key|authkey|auth_key|crtfc_key|token|access_token|secret)=)[^&#\s\"']+")


def _env_secrets() -> list[str]:
    """환경 변수 가운데 키·비밀값으로 보이는 것의 값 (주소에 쓰이는 꼴 포함)."""
    from urllib.parse import quote, unquote

    out = []
    for name, value in os.environ.items():
        if value and len(value) >= 8 and any(w in name.upper() for w in ("KEY", "SECRET", "TOKEN")):
            out += [value, unquote(value), quote(value, safe="")]
    return out


def _verify():
    """인증서 검증에 쓸 것. 검증은 끄지 않는다.

    본인 PC 에서는 운영체제의 인증서 저장소로 검증한다. 중간 인증서를 보내지 않는 관공서 누리집
    (중구청, DDP 등)은 브라우저처럼 운영체제가 중간 인증서를 찾아 줘야 검증이 된다.
    그 밖의 환경(GitHub)은 전과 같이 기본 인증서 묶음을 쓴다.
    """
    if config.run_env() != "pc":
        return True
    try:
        import ssl
        import truststore
    except ImportError:
        return True
    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


class Fetcher:
    def __init__(self, source_id: str | None = None, secrets: list[str] | None = None):
        name = config.require("COLLECTOR_NAME")
        contact = config.require("COLLECTOR_CONTACT")
        self.user_agent = f"{name} (+{contact})"
        self.source_id = source_id
        # 넘겨받은 값에 더해, 환경 변수의 키·비밀값은 누가 만든 요청 도구든 언제나 가린다.
        self.secrets = sorted({s for s in [*(secrets or []), *_env_secrets()] if s}, key=len, reverse=True)
        self.client = httpx.Client(
            headers={"User-Agent": self.user_agent},
            timeout=30.0,
            follow_redirects=False,
            limits=httpx.Limits(max_connections=1),
            verify=_verify(),
        )
        self._robots: dict[str, RobotFileParser | None] = {}
        self._blocked: set[str] | None = None     # 처음 요청할 때 DB 의 열린 과제에서 읽는다
        self._saved = 0
        self.deny_host = None                     # 호스트를 받아 '열지 않을 곳'이면 사유를 돌려주는 함수
        self.log: list[dict] = []

    # ── 내부 ──────────────────────────────────────────────────────────
    def _redact(self, text: str) -> str:
        for s in self.secrets:
            text = text.replace(s, "***")
        return _KEY_PARAM.sub(r"\1***", text)   # 모르는 키라도 키 칸의 값은 남기지 않는다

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

    @staticmethod
    def _host(url: str) -> str:
        return (urlsplit(url).hostname or "").removeprefix("www.")      # 포트는 뗀다

    def _stopped(self) -> set[str]:
        if self._blocked is None:
            from collector.common import db
            try:
                rows = db.select_all("review_task", "target_id", kind="blocked_host", status="open")
                self._blocked = {r["target_id"] for r in rows if r["target_id"]}
            except Exception as e:             # DB 를 못 읽어도 요청 도구는 돌아야 한다 (시험, 실사)
                print("경고: 차단된 호스트 목록을 읽지 못함 (", type(e).__name__, "). 이번 실행은 목록 없이 돈다")
                self._blocked = set()
        return self._blocked

    def _block(self, host: str, status: int) -> None:
        self._stopped().add(host)
        from collector.common import db
        try:
            db.client().table("review_task").insert({
                "kind": "blocked_host", "target_type": "host", "target_id": host,
                "title": f"차단 응답 {status}: {host} (이 과제를 닫을 때까지 자동으로 열지 않음)"}).execute()
        except Exception as e:
            print("경고: 차단 과제를 남기지 못함 (", type(e).__name__, "):", host)

    def _send(self, url: str, params: dict | None, kind: str = "web") -> httpx.Response:
        host = urlsplit(url).netloc
        if self._host(url) in self._stopped():
            raise HostBlocked(host)
        req = self.client.build_request("GET", url, params=params)
        with HostGate(self._host(url), self._interval(url)):   # 다른 프로세스와도 차례를 맞춘다
            try:
                resp = self.client.send(req)
            except httpx.HTTPError as e:
                self._record(str(req.url), None)
                raise RuntimeError(f"요청 실패: {self._redact(str(req.url))} ({type(e).__name__})") from None
        self._record(str(req.url), resp.status_code)
        if resp.status_code in BLOCK_CODES:
            if kind == "api":
                # 인증키로 쓰는 공공 API 의 403·429 는 그 API 하나의 권한(활용신청)·한도 문제다.
                # 같은 호스트의 다른 API 까지 멈추지 않도록 과제로 남기지 않고, 이번 요청만 실패로 돌린다.
                raise HostBlocked(f"{host} 응답 {resp.status_code} (API 권한 또는 한도)")
            self._block(self._host(url), resp.status_code)
            raise HostBlocked(f"{host} 응답 {resp.status_code}")
        return resp

    def _interval(self, url: str) -> float:
        """이 호스트에 둘 요청 간격. robots.txt 를 이미 읽었고 Crawl-delay 가 있으면 그 값을 따른다."""
        parts = urlsplit(url)
        parser = self._robots.get(f"{parts.scheme}://{parts.netloc}")
        delay = None
        if parser is not None:
            try:
                delay = parser.crawl_delay(self.user_agent)
            except Exception:
                delay = None
        return min(max(MIN_INTERVAL_SEC, float(delay or 0)), MAX_INTERVAL_SEC)

    def _robots_for(self, url: str) -> RobotFileParser | None:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            parser: RobotFileParser | None = None
            try:
                resp = self._send(origin + "/robots.txt", None)
                # 규칙 파일이 같은 누리집의 다른 주소(http↔https, www 유무)로 넘겨지면 따라가서 읽는다
                # (로봇 배제 표준 RFC 9309 는 넘김을 5번까지 따르라고 한다). 다른 누리집으로 넘겨지면 따르지 않는다.
                for _ in range(MAX_REDIRECTS):
                    if resp.status_code not in (301, 302, 303, 307, 308) or "location" not in resp.headers:
                        break
                    target = urljoin(str(resp.url), resp.headers["location"])
                    # '//robots.txt' 처럼 빗금이 겹친 주소로 넘기는 서버가 있다 (DDP).
                    if self._host(target) != self._host(origin) or re.sub(r"/+", "/", urlsplit(target).path) != "/robots.txt":
                        break
                    resp = self._send(target, None)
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
        if kind not in ("web", "api"):
            raise ValueError(kind)
        for _ in range(MAX_REDIRECTS + 1):
            if kind == "web":
                why = self.deny_host(self._host(url)) if self.deny_host else None
                if why:
                    raise RobotsDisallowed(f"{urlsplit(url).netloc}: {why}")
                status = self.robots_status(url)
                if status != "allowed":
                    raise RobotsDisallowed(f"{urlsplit(url).netloc}: robots {status}")
            resp = self._send(url, params, kind)
            if resp.status_code not in (301, 302, 303, 307, 308) or "location" not in resp.headers:
                return resp
            url, params = urljoin(str(resp.url), resp.headers["location"]), None
        raise RuntimeError("요청 실패: 주소가 너무 여러 번 넘겨짐")

    def flush(self) -> None:
        """이번 실행의 요청 기록을 fetch_log 테이블에 넣는다. 못 넣어도 임시 파일에는 남아 있다."""
        rows, self._saved = self.log[self._saved:], len(self.log)
        if not rows:
            return
        from collector.common import db
        try:
            db.upsert_plain("fetch_log", rows)
        except Exception as e:
            print("요청 기록을 DB 에 넣지 못함:", type(e).__name__)

    def close(self) -> None:
        self.flush()
        self.client.close()
