"""DB 접속. 수집·처리는 비밀 키로 접속한다 (웹 코드에서는 쓰지 않는다)."""

from __future__ import annotations

from functools import lru_cache
from typing import Iterable, Iterator

from supabase import Client, create_client

from collector.common import config

CHUNK = 500


@lru_cache(maxsize=1)
def client() -> Client:
    config.load_env()
    return create_client(config.supabase_url(), config.supabase_secret_key())


def chunks(rows: list, size: int = CHUNK) -> Iterator[list]:
    for i in range(0, len(rows), size):
        yield rows[i:i + size]


def select_all(table: str, columns: str, **eq) -> list[dict]:
    """조건에 맞는 모든 행을 쪽 단위로 읽는다."""
    out: list[dict] = []
    start = 0
    while True:
        q = client().table(table).select(columns)
        for key, value in eq.items():
            q = q.eq(key, value)
        page = q.range(start, start + 999).execute().data
        out.extend(page)
        if len(page) < 1000:
            return out
        start += 1000


def upsert_plain(table: str, rows: list[dict]) -> None:
    """그냥 넣기 (묶음으로)."""
    for part in chunks(rows):
        client().table(table).insert(part, returning="minimal").execute()


def upsert(table: str, rows: Iterable[dict], on_conflict: str, *, ignore_duplicates: bool = False) -> int:
    rows = list(rows)
    for part in chunks(rows):
        client().table(table).upsert(
            part, on_conflict=on_conflict, ignore_duplicates=ignore_duplicates,
            returning="minimal").execute()
    return len(rows)
