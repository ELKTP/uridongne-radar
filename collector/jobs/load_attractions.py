"""관광공사 관광지 목록으로 수도권의 장소 사전과 관심 장소(spot)를 채운다 (무료, 공공 API).

    python -m collector.jobs.load_attractions --dry-run    받아서 건수만 본다 (요청 약 30건, 2분)
    python -m collector.jobs.load_attractions              넣는다

출처: 한국관광공사 국문 관광정보 서비스 (공공데이터포털 B551011/KorService2) areaBasedList2, contentTypeId=12(관광지).
  2026-12-15 확인: 서울 768, 인천 467, 경기 1,546곳. 칸 title, addr1, mapx(경도), mapy(위도), contentid, lclsSystm1(대분류).

넣는 것
  place: 좌표는 이 API 가 준 값 그대로(coord_source = public_data).
  spot : id 는 'ta-<contentid>'. 등급 하. 문화시설 목록(kc-)과 같이, 고른 사람이 생기거나 운영자가 등급을 올리기 전에는
         탐색하지 않는다(web_search.explored). 관심 장소 추가 화면에서는 찾는 말을 넣었을 때만 나온다.
넣지 않는 것
  - 주소로 시군구를 정할 수 없거나 좌표가 없는 곳 (짐작하지 않는다)
  - 같은 지역에 이름이 같은 관심 장소가 이미 있는 곳 (괄호·빈칸을 빼고 견준다)
이름 뒤의 괄호('자운암(서울)')는 빼고, 원래 표기는 다른 이름으로 남긴다.
"""

from __future__ import annotations

import argparse
import re
from collections import Counter
from urllib.parse import unquote

from collector.common import config, db
from collector.sources import tour_festival as tour
from collector.sources._fetch import api_fetcher

PREFIX = "ta-"
PAGE = 100
SIDO = ("11", "28", "41")                      # 서울, 인천, 경기
TYPES = {"NA": "자연명소", "HS": "역사명소"}      # lclsSystm1. 그 밖은 '관광지'
_PAREN = re.compile(r"\s*(\([^)]*\)|\[[^\]]*\])\s*")


def core(name: str | None) -> str:
    return "".join(_PAREN.sub(" ", name or "").split()).lower()


def attraction(row: dict) -> tuple[dict, dict] | None:
    """관광지 한 행 → (place, spot). 지역이나 좌표를 정할 수 없으면 None."""
    region_id = tour.region_of(row)
    title = " ".join((row.get("title") or "").split())
    try:
        lng, lat = float(row.get("mapx") or 0), float(row.get("mapy") or 0)
    except ValueError:
        return None
    if not region_id or not title or not row.get("contentid") or not (33 < lat < 39 and 124 < lng < 132):
        return None
    name = " ".join(_PAREN.sub(" ", title).split())
    if len(name) < 2:
        name = title
    key = f"{PREFIX}{row['contentid']}"
    place = {"id": key, "region_id": region_id, "name": name, "address": row.get("addr1") or None,
             "lat": round(lat, 6), "lng": round(lng, 6), "coord_source": "public_data", "spot_id": key}
    spot = {"id": key, "region_id": region_id, "name": name, "aliases": [title] if title != name else [],
            "type": TYPES.get(row.get("lclsSystm1") or "", "관광지"), "site": None, "hashtags": [],
            "grade": "하", "status": "active"}
    return place, spot


def plan(rows: list[dict], spots: list[dict]) -> tuple[list[tuple[dict, dict]], Counter]:
    """(넣을 것, 넣지 않은 까닭별 건수). spots 는 지금 있는 관심 장소(합쳐진 것 포함)."""
    taken = {(s["region_id"], core(n)) for s in spots for n in [s["name"], *(s.get("aliases") or [])]}
    have = {s["id"] for s in spots}
    out, skipped = [], Counter()
    for row in rows:
        made = attraction(row)
        if not made:
            skipped["지역·좌표 없음"] += 1
            continue
        place, spot = made
        if spot["id"] in have:                      # 이미 넣은 곳은 다시 쓰지 않는다 (올린 등급·합침 표시를 지키려고)
            skipped["이미 넣음"] += 1
            continue
        if (spot["region_id"], core(spot["name"])) in taken:
            skipped["같은 이름의 관심 장소가 있음"] += 1
            continue
        taken.add((spot["region_id"], core(spot["name"])))
        out.append((place, spot))
    return out, skipped


def fetch(fetcher) -> list[dict]:
    key = unquote(config.require("DATA_GO_KR_KEY"))
    rows: list[dict] = []
    for sido in SIDO:
        got, page, total = [], 1, None
        while total is None or len(got) < total:
            data = fetcher.get(f"{tour.BASE}/areaBasedList2", {
                **tour._common(key), "contentTypeId": 12, "lDongRegnCd": sido,
                "numOfRows": PAGE, "pageNo": page, "arrange": "A"}, kind="api").json()
            part, total = tour._rows(data)
            if not part:
                break
            got += part
            page += 1
        print(f"    시·도 {sido}: 관광지 {len(got)}곳 (목록 전체 {total})")
        rows += got
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    config.load_env()

    fetcher = api_fetcher("api-tourapi")
    try:
        rows = fetch(fetcher)
    finally:
        fetcher.close()
    spots = db.select_all("spot", "id,name,region_id,aliases")
    made, skipped = plan(rows, spots)
    by_region = Counter(s["region_id"] for _, s in made)
    print(f"받은 관광지 {len(rows)}곳 → 넣을 것 {len(made)}곳, 넣지 않은 것 {dict(skipped)}")
    print("지역별:", dict(by_region.most_common()))
    print("종류별:", dict(Counter(s["type"] for _, s in made)))
    if args.dry_run:
        return 0
    for part in db.chunks(made, 500):
        db.upsert("spot", [s for _, s in part], "id")      # place 가 spot 을 가리키므로 spot 먼저
        db.upsert("place", [p for p, _ in part], "id")
    print(f"넣음: 관심 장소·장소 사전 {len(made)}곳")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
