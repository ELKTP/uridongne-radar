"""경기데이터드림 '경기도 문화 행사 현황' (경기문화재단 등록분, openapi.gg.go.kr/GGCULTUREVENTSTUS).

실제 응답으로 확인한 것 (2026-12-05)
- 요청: KEY, Type=json, pIndex(쪽), pSize(쪽 크기). 응답은 {서비스명: [{head: [...]}, {row: [...]}]}.
- 칸: INST_NM(등록 기관), TITLE, CATEGORY_NM(전시·교육·공연…), URL(경기문화재단 안내 쪽), HMPG_URL(주최 측 원문),
  EVENT_TM_INFO, PARTCPT_EXPN_INFO, TELNO_INFO, HOST_INST_NM(주최), BEGIN_DE·END_DE·WRITNG_DE('YYYYMMDD'), IMAGE_URL
- 장소 칸과 시군 칸이 없다. 지역은 주최 기관 이름·제목·문의처에 적힌 시군 이름으로 정하고, 없으면 경기도(광역)로 둔다.
- IMAGE_URL 은 글자가 깨져 와서 쓰지 않는다.
- 전체 약 3,200행(지난 행사 포함). 끝나지 않은 행사만 넣는다.

키(GG_DATA_KEY)가 없으면 건너뛴다 (GitHub 에 키를 아직 넣지 않았을 때 다른 출처까지 실패로 보이지 않게).
"""

from __future__ import annotations

import re
from datetime import date

from collector.common import config, regions
from collector.common.http import Fetcher
from collector.sources import _normalize as n

SOURCE_ID = "api-gg-culture"
SERVICE = "GGCULTUREVENTSTUS"
URL = f"https://openapi.gg.go.kr/{SERVICE}"
PAGE = 1000
# 주최가 공공으로 보이는 이름. 그 밖은 민간 행사로 둔다.
_PUBLIC_HOST = re.compile(r"[시군구]청?(\s|,|/|$)|경기도|재단|공사|공단|박물관|미술관|도서관|문화원|문화의전당|교육청|센터")
# '성남문화재단' 처럼 '시' 없이 적힌 주최 이름용. 다른 뜻과 겹치는 이름(광주광역시, 구리)은 뺀다.
_STEMS = {name[:-1]: rid for name, rid in regions.GYEONGGI.items() if name[:-1] not in ("광주", "구리")}


def fetch(fetcher: Fetcher) -> list[dict]:
    key = config.optional("GG_DATA_KEY")
    if not key:
        print("    경기데이터드림: GG_DATA_KEY 가 없어 건너뜀")
        return []
    rows, page, total = [], 1, None
    while total is None or (page - 1) * PAGE < total:
        data = fetcher.get(URL, {"KEY": key, "Type": "json", "pIndex": page, "pSize": PAGE}, kind="api").json()
        body = data.get(SERVICE)
        if not body:
            result = data.get("RESULT") or {}
            if result.get("CODE") == "INFO-200":           # 해당하는 자료 없음
                break
            raise RuntimeError(f"경기데이터드림: {result.get('CODE')} {result.get('MESSAGE')}")
        total = int(body[0]["head"][0]["list_total_count"])
        got = body[1]["row"]
        if not got:
            break
        rows += got
        page += 1
    today = f"{config.today_kst():%Y%m%d}"
    live = [r for r in rows if (r.get("END_DE") or "") >= today]
    print(f"    경기데이터드림: 전체 {len(rows)}건 중 끝나지 않은 행사 {len(live)}건")
    return live


def region_of(row: dict) -> str:
    host = row.get("HOST_INST_NM") or ""
    text = " ".join([host, row.get("TITLE") or "", row.get("TELNO_INFO") or ""])
    for name in sorted(regions.GYEONGGI, key=len, reverse=True):      # '남양주시' 를 '양주시' 보다 먼저
        if name in text:
            return f"gyeonggi-{regions.GYEONGGI[name]}"
    for stem in sorted(_STEMS, key=len, reverse=True):
        if stem in host:
            return f"gyeonggi-{_STEMS[stem]}"
    return "gyeonggi"


def _ymd(value) -> date | None:
    text = str(value or "")
    try:
        return date(int(text[:4]), int(text[4:6]), int(text[6:8])) if len(text) == 8 else None
    except ValueError:
        return None


def row_id(row: dict) -> str | None:
    tail = (row.get("URL") or "").rstrip("/").rsplit("/", 1)[-1]
    return tail if re.fullmatch(r"[0-9A-Za-z]{8,}", tail) else None


def normalize(row: dict, *, today: date) -> dict | None:
    start, end = _ymd(row.get("BEGIN_DE")), _ymd(row.get("END_DE"))
    title, external_id = n.clean(row.get("TITLE")), row_id(row)
    link = n.usable_link(row.get("HMPG_URL"), row.get("URL"))        # 주최 측 원문이 먼저, 없으면 재단 안내 쪽
    if not title or not external_id or not link or not start or not end or start > end or end < today:
        return None
    host = n.clean(row.get("HOST_INST_NM"))
    draft = {
        "region_id": region_of(row),
        "source_id": SOURCE_ID,
        "external_id": external_id,
        "category": "public_event" if _PUBLIC_HOST.search(host or "") else "private_private_space",
        "subtype": n.clean(row.get("CATEGORY_NM")),
        "title": title,
        "start_date": start,
        "end_date": end,
        "time_text": n.clean(row.get("EVENT_TM_INFO")),
        "place_text": None,                    # 장소 칸이 없는 자료다
        "organizer": host,
        "target_text": None,
        "cost_text": n.clean(row.get("PARTCPT_EXPN_INFO")),
        "apply_start": None,
        "apply_end": None,
        "apply_method": None,
        "contact": n.org_phone(row.get("TELNO_INFO")),
        "verify_level": "confirmed",           # 경기도가 공공 API 로 내는 등록 정보
        "poster_status": "missing",
        "poster_source": None,
        "interests": ["문화"],
        "target_ages": [],
        "_link": link,
        "_place": None,
        "_details": [],
        "_raw": row,
    }
    return n.finish(draft, today=today)


def prepare(drafts: list[dict], places: list[dict], items: list[dict]) -> list[dict]:
    return n.drop_known(drafts, items, SOURCE_ID)
