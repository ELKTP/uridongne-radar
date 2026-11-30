"""설정. 비밀값은 환경 변수에서만 읽고, 로그에 찍지 않는다."""

from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
SEED_DIR = ROOT / "data" / "seed"
PROMPT_DIR = ROOT / "prompts" / "runtime"
KST = ZoneInfo("Asia/Seoul")

REGION_ID = "seoul-jongno"
BACKFILL_FROM = date(2025, 7, 1)  # 최초 DB 구축의 조사 대상 시작일


def load_env() -> None:
    """PC 에서는 .env 를 읽는다. Actions 에서는 Secrets 가 이미 환경 변수로 들어온다."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def require(name: str) -> str:
    """필수 환경 변수. 없으면 이름만 알리고 멈춘다 (값은 찍지 않는다)."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"환경 변수 {name} 이(가) 비어 있습니다. .env 또는 Secrets 를 확인하세요.")
    return value


def optional(name: str, default: str = "") -> str:
    return os.environ.get(name, "").strip() or default


def run_env() -> str:
    return optional("RUN_ENV", "pc")


def now_kst() -> datetime:
    return datetime.now(KST)


def today_kst() -> date:
    return now_kst().date()
