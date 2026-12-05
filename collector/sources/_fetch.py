"""공공 API 의 전체 행을 쪽 단위로 받아 오는 공용 함수."""

from __future__ import annotations

from urllib.parse import unquote

from collector.common import config
from collector.common.http import Fetcher

SEOUL_BASE = "http://openapi.seoul.go.kr:8088/{key}/json/{service}/{start}/{end}/"
SEOUL_PAGE = 1000          # 서울 열린데이터광장은 한 번에 1,000행까지
ODCLOUD_PAGE = 500


def api_fetcher(source_id: str) -> Fetcher:
    """인증키를 기록에서 가리도록 설정한 요청 도구."""
    secrets = [config.optional("SEOUL_OPENDATA_KEY"), config.optional("DATA_GO_KR_KEY"),
               unquote(config.optional("DATA_GO_KR_KEY")), config.optional("GG_DATA_KEY")]
    return Fetcher(source_id=source_id, secrets=secrets)


def seoul_rows(fetcher: Fetcher, service: str) -> list[dict]:
    key = config.require("SEOUL_OPENDATA_KEY")
    rows: list[dict] = []
    start, total = 1, None
    while total is None or start <= total:
        url = SEOUL_BASE.format(key=key, service=service, start=start, end=start + SEOUL_PAGE - 1)
        data = fetcher.get(url, kind="api").json()
        body = data.get(service)
        if not body:
            # 끝을 넘겼거나 오류. 오류 코드는 RESULT 에 들어 있다.
            code = (data.get("RESULT") or {}).get("CODE", "")
            if code == "INFO-200":      # 해당하는 데이터가 없음
                break
            raise RuntimeError(f"{service}: 예상과 다른 응답 {code}")
        total = int(body["list_total_count"])
        rows.extend(body["row"])
        start += SEOUL_PAGE
    return rows


def odcloud_rows(fetcher: Fetcher, url: str) -> list[dict]:
    key = unquote(config.require("DATA_GO_KR_KEY"))
    rows: list[dict] = []
    page, total = 1, None
    while total is None or len(rows) < total:
        resp = fetcher.get(url, {"page": page, "perPage": ODCLOUD_PAGE, "serviceKey": key}, kind="api")
        if resp.status_code != 200:
            raise RuntimeError(f"odcloud: HTTP {resp.status_code}")
        data = resp.json()
        total = int(data["totalCount"])
        if not data["data"]:
            break
        rows.extend(data["data"])
        page += 1
    return rows
