"""공공 API 3종의 실제 호출을 확인하고, 응답 표본을 tests/fixtures/api/ 에 저장한다.

실행: python -m collector.jobs.probe_apis
호출 수: API 마다 1건(서비스 이름 후보가 여럿이면 후보 수만큼), 각 5행만 요청한다.
인증키는 출력하지 않는다. 응답에 키가 섞여 있으면 가린 뒤 저장한다.
"""

from __future__ import annotations

import json
import sys
from urllib.parse import unquote

from collector.common import config
from collector.common.http import Fetcher

FIXTURES = config.ROOT / "tests" / "fixtures" / "api"

SEOUL_BASE = "http://openapi.seoul.go.kr:8088/{key}/json/{service}/1/5/"
# 서울시 공공서비스예약은 서비스 이름을 실제 응답으로 확인한다.
SEOUL_SERVICES = {
    "seoul-culture-event": ["culturalEventInfo"],
    "seoul-reservation": ["tvYeyakCOllect", "ListPublicReservationCulture"],
}
GOV24_URL = "https://api.odcloud.kr/api/gov24/v3/serviceList"


def _save(name: str, text: str, secrets: list[str]) -> None:
    for s in secrets:
        text = text.replace(s, "***")
    FIXTURES.mkdir(parents=True, exist_ok=True)
    (FIXTURES / f"{name}.json").write_text(text, encoding="utf-8", newline="\n")


def _describe(data) -> str:
    """응답의 뼈대만 요약한다 (필드 이름과 건수)."""
    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, dict) and isinstance(value.get("row"), list):
                rows = value["row"]
                fields = ", ".join(rows[0].keys()) if rows else "(행 없음)"
                return (f"서비스 {key}, 전체 {value.get('list_total_count')}건, "
                        f"받은 행 {len(rows)}건\n    필드: {fields}")
        if isinstance(data.get("data"), list):
            rows = data["data"]
            fields = ", ".join(rows[0].keys()) if rows else "(행 없음)"
            return (f"전체 {data.get('totalCount')}건, 받은 행 {len(rows)}건\n    필드: {fields}")
        return "예상과 다른 응답: " + json.dumps(data, ensure_ascii=False)[:300]
    return "예상과 다른 응답"


def main() -> int:
    config.load_env()
    seoul_key = config.require("SEOUL_OPENDATA_KEY")
    gov_key = unquote(config.require("DATA_GO_KR_KEY"))   # 인코딩된 키를 넣었어도 한 번만 인코딩되게
    secrets = [seoul_key, gov_key, config.require("DATA_GO_KR_KEY")]
    fetcher = Fetcher(secrets=secrets)
    ok = 0

    for name, services in SEOUL_SERVICES.items():
        for service in services:
            resp = fetcher.get(SEOUL_BASE.format(key=seoul_key, service=service), kind="api")
            try:
                data = resp.json()
            except ValueError:
                print(f"[{name}] {service}: HTTP {resp.status_code}, JSON 이 아님")
                continue
            if isinstance(data, dict) and service in data:
                _save(f"{name}.{service}", resp.text, secrets)
                print(f"[{name}] 성공 (HTTP {resp.status_code})\n    {_describe(data)}")
                ok += 1
            else:
                msg = json.dumps(data, ensure_ascii=False)[:200]
                for s in secrets:
                    msg = msg.replace(s, "***")
                print(f"[{name}] {service}: 실패 (HTTP {resp.status_code}) {msg}")

    resp = fetcher.get(GOV24_URL, {"page": 1, "perPage": 5, "serviceKey": gov_key}, kind="api")
    try:
        data = resp.json()
    except ValueError:
        data = None
    if resp.status_code == 200 and isinstance(data, dict) and isinstance(data.get("data"), list):
        _save("gov-benefit.serviceList", resp.text, secrets)
        print(f"[gov-benefit] 성공 (HTTP 200)\n    {_describe(data)}")
        ok += 1
    else:
        body = resp.text[:200]
        for s in secrets:
            body = body.replace(s, "***")
        print(f"[gov-benefit] 실패 (HTTP {resp.status_code}) {body}")

    fetcher.close()
    print(f"\n요청 {len(fetcher.log)}건, 성공한 표본 {ok}개")
    return 0


if __name__ == "__main__":
    sys.exit(main())
