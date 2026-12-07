"""요청 도구의 규칙 시험: 차단 기억, 넘겨질 때의 재검사, 열지 않을 호스트. 실제 요청은 하지 않는다."""

import httpx
import pytest

from collector.common import http


@pytest.fixture
def fetcher(monkeypatch, tmp_path):
    monkeypatch.setenv("COLLECTOR_NAME", "test-bot")
    monkeypatch.setenv("COLLECTOR_CONTACT", "test@example.org")
    monkeypatch.setattr(http, "GATE_DIR", tmp_path / "gate")
    monkeypatch.setattr(http, "LOG_FILE", tmp_path / "fetch_log.jsonl")
    monkeypatch.setattr(http.time, "sleep", lambda s: None)
    f = http.Fetcher()
    f._blocked = set()                                   # DB 를 읽지 않게
    f.blocked_tasks = []
    monkeypatch.setattr(f, "_block", lambda host, status: (f._blocked.add(host), f.blocked_tasks.append(host)))
    f.sent = []

    def send(req):
        f.sent.append(str(req.url))
        return f.replies.pop(0)

    monkeypatch.setattr(f.client, "send", send)
    monkeypatch.setattr(f, "robots_status", lambda url: "allowed")
    yield f
    f.client.close()


def reply(status=200, location=None, url="https://a.kr/1"):
    headers = {"location": location} if location else {}
    return httpx.Response(status, headers=headers, request=httpx.Request("GET", url), text="ok")


def test_blocked_host_is_remembered_and_not_requested_again(fetcher):
    fetcher.replies = [reply(403)]
    with pytest.raises(http.HostBlocked):
        fetcher.get("https://www.a.kr/1")
    assert fetcher.blocked_tasks == ["a.kr"]
    with pytest.raises(http.HostBlocked):
        fetcher.get("https://a.kr/2")                    # 다시 보내지 않는다
    assert len(fetcher.sent) == 1


def test_denied_host_is_never_requested_even_through_a_redirect(fetcher):
    fetcher.deny_host = lambda host: "기관 누리집" if host.endswith("go.kr") else None
    with pytest.raises(http.RobotsDisallowed):
        fetcher.get("https://x.go.kr/1")
    assert fetcher.sent == []
    fetcher.replies = [reply(302, location="https://y.go.kr/2")]
    with pytest.raises(http.RobotsDisallowed):
        fetcher.get("https://a.kr/1")                    # 넘겨진 곳이 열지 않을 호스트
    assert fetcher.sent == ["https://a.kr/1"]


def test_redirect_within_allowed_hosts_is_followed_and_logged(fetcher):
    fetcher.replies = [reply(301, location="/moved"), reply(200, url="https://a.kr/moved")]
    assert fetcher.get("https://a.kr/1").status_code == 200
    assert fetcher.sent == ["https://a.kr/1", "https://a.kr/moved"] and len(fetcher.log) == 2


def test_host_gate_spaces_requests(monkeypatch, tmp_path):
    slept = []
    monkeypatch.setattr(http, "GATE_DIR", tmp_path / "gate")
    monkeypatch.setattr(http.time, "sleep", slept.append)
    with http.HostGate("a.kr"):
        pass
    with http.HostGate("a.kr"):                          # 바로 이어 나가면 3초 가까이 기다린다
        pass
    with http.HostGate("b.kr"):                          # 다른 호스트는 기다리지 않는다
        pass
    assert len(slept) == 1 and 2.5 < slept[0] <= 3.0


def test_keys_are_masked_even_without_being_told(monkeypatch, fetcher):
    monkeypatch.setenv("SOME_API_KEY", "abcdef1234567890")
    f = http.Fetcher()
    assert "abcdef1234567890" not in f._redact("https://a.kr/x?p=1&other=abcdef1234567890")
    assert f._redact("https://a.kr/x?serviceKey=zzzzzzzzzz&p=1") == "https://a.kr/x?serviceKey=***&p=1"
    f.client.close()


def test_host_gate_waits_in_full_when_the_clock_went_back(monkeypatch, tmp_path):
    slept = []
    monkeypatch.setattr(http, "GATE_DIR", tmp_path / "gate")
    monkeypatch.setattr(http.time, "sleep", slept.append)
    with http.HostGate("a.kr"):
        pass
    now = http.time.time()
    monkeypatch.setattr(http.time, "time", lambda: now - 100)
    with http.HostGate("a.kr"):
        pass
    assert slept and slept[-1] == 3.0


def test_crawl_delay_from_robots_sets_the_interval(fetcher):
    from urllib.robotparser import RobotFileParser
    slow, huge, none = RobotFileParser(), RobotFileParser(), RobotFileParser()
    slow.parse(["User-agent: *", "Crawl-delay: 10", "Allow: /"])
    huge.parse(["User-agent: *", "Crawl-delay: 600"])
    none.parse(["User-agent: *", "Allow: /"])
    fetcher._robots = {"https://slow.kr": slow, "https://huge.kr": huge, "https://none.kr": none, "https://bad.kr": None}
    assert fetcher._interval("https://slow.kr/a") == 10.0
    assert fetcher._interval("https://huge.kr/a") == http.MAX_INTERVAL_SEC      # 너무 긴 값은 상한까지만
    assert fetcher._interval("https://none.kr/a") == http.MIN_INTERVAL_SEC
    assert fetcher._interval("https://bad.kr/a") == http.MIN_INTERVAL_SEC       # 규칙을 못 읽은 곳
    assert fetcher._interval("https://new.kr/a") == http.MIN_INTERVAL_SEC       # 아직 읽지 않은 곳


def test_robots_redirect_is_followed_only_within_the_same_site(fetcher, monkeypatch):
    f = fetcher
    monkeypatch.setattr(f, "robots_status", http.Fetcher.robots_status.__get__(f))   # 진짜 robots 확인을 쓴다
    rules = httpx.Response(200, request=httpx.Request("GET", "https://a.kr/robots.txt"),
                           text="\n".join(["User-agent: *", "Disallow: /private"]))
    # http 의 규칙 파일이 같은 누리집의 https 로 넘겨진다 → 따라가서 읽는다
    f.replies = [reply(301, "http://www.a.kr//robots.txt", url="http://a.kr/robots.txt"),      # 빗금이 겹친 주소로 넘기는 서버도 있다
                 reply(301, "https://a.kr/robots.txt", url="http://www.a.kr//robots.txt"), rules]
    assert f.robots_status("http://a.kr/list") == "allowed" and f.robots_status("http://a.kr/private/1") == "disallowed"
    assert f.sent == ["http://a.kr/robots.txt", "http://www.a.kr//robots.txt", "https://a.kr/robots.txt"]
    # 다른 누리집으로 넘겨지면 따르지 않고 '확인하지 못함'
    f.replies = [reply(301, "https://other.kr/robots.txt", url="https://b.kr/robots.txt")]
    assert f.robots_status("https://b.kr/list") == "unknown"
    # 규칙 파일이 아닌 화면(첫 화면 등)으로 넘겨져도 따르지 않는다
    f.replies = [reply(302, "https://c.kr/main.do", url="https://c.kr/robots.txt")]
    assert f.robots_status("https://c.kr/list") == "unknown"
    assert len(f.sent) == 5


def test_api_permission_error_does_not_stop_the_whole_host(fetcher):
    fetcher.replies = [reply(403, url="https://apis.a.kr/one"), reply(200, url="https://apis.a.kr/two")]
    with pytest.raises(http.HostBlocked):
        fetcher.get("https://apis.a.kr/one", kind="api")        # 활용신청을 하지 않은 API
    assert fetcher.blocked_tasks == []
    assert fetcher.get("https://apis.a.kr/two", kind="api").status_code == 200    # 같은 호스트의 다른 API 는 계속 된다
    fetcher.replies = [reply(403, url="https://b.kr/1")]
    with pytest.raises(http.HostBlocked):
        fetcher.get("https://b.kr/1")                           # 기관 누리집의 차단 응답은 그대로 멈춘다
    assert fetcher.blocked_tasks == ["b.kr"]
