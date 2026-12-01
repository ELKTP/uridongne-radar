"""서비스 내부 LLM 호출. 모든 호출은 여기를 거친다.

- 프롬프트는 prompts/runtime/<이름>.md 의 '## 시스템 프롬프트'와 '## 입력'에서 읽는다.
- 모델 이름은 환경 변수 LLM_MODEL_LIGHT / LLM_MODEL_STRONG 으로 정한다.
- 호출 전에 월 상한(CAP_LLM_MONTHLY_USD)을 확인하고, 호출마다 usage_log 에 적는다.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import anthropic

from collector.common import config, db

# 100만 토큰당 달러 (입력, 출력). 2026-11-03 기준 가격표. 표에 없는 모델은 호출하지 않는다.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}
MAX_TOKENS = 8000


class CapReached(Exception):
    """월 상한에 닿았다. 조용히 넘기지 않고 멈춘다."""


@dataclass
class Reply:
    text: str
    model: str
    tokens_in: int
    tokens_out: int
    usd: float
    blocks: list = field(default_factory=list)   # 답의 모든 조각 (도구 결과 포함)
    searches: int = 0                            # 서버가 실행한 웹 검색 횟수


def load_prompt(name: str) -> tuple[str, str]:
    """(시스템 프롬프트, 입력 양식)"""
    text = (config.PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")
    system = re.search(r"^## 시스템 프롬프트\s*\n(.*?)(?=^## )", text, re.S | re.M)
    template = re.search(r"^## 입력\s*\n+```\n(.*?)\n```", text, re.S | re.M)
    if not system or not template:
        raise ValueError(f"{name}.md 에서 시스템 프롬프트나 입력 양식을 찾지 못했다")
    return system.group(1).strip(), template.group(1)


def fill(template: str, values: dict[str, str]) -> str:
    return re.sub(r"\{\{(.+?)\}\}", lambda m: values.get(m.group(1).strip(), ""), template)


def model_name(tier: str) -> str:
    name = config.require("LLM_MODEL_LIGHT" if tier == "light" else "LLM_MODEL_STRONG")
    if name not in PRICES:
        raise ValueError(f"가격표에 없는 모델: {name}")
    return name


def spent_this_month() -> float:
    month = f"{config.today_kst():%Y-%m}"
    rows = db.select_all("usage_log", "est_usd", month=month, channel="llm")
    return float(sum(float(r["est_usd"]) for r in rows))


def cap_usd() -> float:
    return float(config.require("CAP_LLM_MONTHLY_USD"))


_client: anthropic.Anthropic | None = None


def call(kind: str, tier: str, system: str, user: str, tools: list | None = None) -> Reply:
    """한 번 호출하고 사용량을 기록한다. 답의 글만 돌려준다."""
    global _client
    spent, cap = spent_this_month(), cap_usd()
    if spent >= cap:
        raise CapReached(f"이번 달 LLM 추정 비용 ${spent:.2f} 가 상한 ${cap:.2f} 에 닿았다")
    _client = _client or anthropic.Anthropic(api_key=config.require("ANTHROPIC_API_KEY"))
    model = model_name(tier)
    resp = _client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        system=system,
        messages=[{"role": "user", "content": user}],
        **({"tools": tools} if tools else {}),
    )
    t_in, t_out = resp.usage.input_tokens, resp.usage.output_tokens
    p_in, p_out = PRICES[model]
    usd = (t_in * p_in + t_out * p_out) / 1_000_000
    db.client().table("usage_log").insert({
        "month": f"{config.today_kst():%Y-%m}", "channel": "llm", "kind": f"{kind}:{tier}",
        "tokens_in": t_in, "tokens_out": t_out, "est_usd": round(usd, 6),
    }).execute()
    text = "".join(b.text for b in resp.content if b.type == "text")
    if resp.stop_reason != "end_turn":
        text = ""                              # 잘렸거나 거절된 답은 쓰지 않는다
    server = getattr(resp.usage, "server_tool_use", None)
    searches = int(getattr(server, "web_search_requests", 0) or 0)
    return Reply(text, model, t_in, t_out, usd, list(resp.content), searches)


def parse_json(text: str) -> dict | None:
    """답에서 JSON 하나를 읽는다. 코드 울타리(```)는 벗긴다. 읽지 못하면 None."""
    body = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None
