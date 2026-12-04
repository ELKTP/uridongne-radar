"""전국 문화시설 정보로 수도권의 장소 사전과 관심 장소(spot)를 채운다 (무료, 공공 API).

    python -m collector.jobs.load_facilities --dry-run    목록만 받아 건수를 본다 (요청 약 12건)
    python -m collector.jobs.load_facilities              이번에 상세 400건까지 (약 20분)
    python -m collector.jobs.load_facilities --limit 800

출처: 한국문화정보원 문화시설 조회서비스 (공공데이터포털 B553457/nopenapi/rest/cultureartspaces).
  목록 5종(공연장·미술관·박물관·문화회관·도서관): seq, culName, culGrpName, culTel, culHomeUrl, gpsX(경도), gpsY(위도)
  상세(detail?seq=): culAddr(주소), culClName(분류) 등
목록에는 주소가 없어, 좌표가 수도권 범위에 드는 시설만 상세를 불러 주소로 시군구를 정한다.
이미 넣은 시설은 다시 부르지 않으므로 여러 번 나누어 돌리면 된다.

넣는 것
  place: 좌표는 이 API 가 준 값 그대로(coord_source = public_data). 지도 서비스로 변환한 좌표가 아니다.
  spot : 이용자가 관심 장소로 고를 수 있게 한다. 등급 하. 고른 사람이 생기기 전에는 탐색하지 않는다(탐색 비용).
"""

from __future__ import annotations

import argparse
import sys
from urllib.parse import unquote

from collector.common import config, db, regions
from collector.sources import _normalize as n
from collector.sources._fetch import api_fetcher
from collector.sources.kcisa_culture import _items

BASE = "https://apis.data.go.kr/B553457/nopenapi/rest/cultureartspaces"
KINDS = {"performingplace": "공연장", "artgallery": "미술관", "museum": "박물관", "hall": "문화회관", "library": "도서관"}
PAGE = 500
PREFIX = "kc-"
_VAGUE = ("근처", "인근", "부근", "앞", "옆", "일대", "일원")     # 시설이 아니라 위치를 적어 둔 행


def facility(row: dict, kind: str, detail: dict) -> tuple[dict, dict] | None:
    """목록 행과 상세 → (place 행, spot 행). 수도권의 시군구를 정할 수 없거나 시설 이름이 아니면 None."""
    name = n.clean(row.get("culName"))
    xy = n.coords(row.get("gpsY"), row.get("gpsX"))
    address = n.clean(detail.get("culAddr"))
    region_id = regions.of_org(" ".join((address or "").split()[:2]))
    if not name or len(name) < 2 or name.endswith(_VAGUE) or not xy or not region_id or "-" not in region_id:
        return None
    key = f"{PREFIX}{row['seq']}"
    site = n.clean(row.get("culHomeUrl"))
    place = {"id": key, "region_id": region_id, "name": name, "address": address, "lat": round(xy[0], 6),
             "lng": round(xy[1], 6), "coord_source": "public_data", "spot_id": key}
    spot = {"id": key, "region_id": region_id, "name": name, "aliases": [], "type": kind,
            "site": site if site and site.startswith("http") else None, "grade": "하", "status": "active"}
    return place, spot


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=400, help="이번에 상세를 부를 시설 수")
    args = ap.parse_args()
    config.load_env()
    key = unquote(config.require("DATA_GO_KR_KEY"))
    fetcher = api_fetcher("api-culture-portal")
    done = {p["id"] for p in db.select_all("place", "id") if p["id"].startswith(PREFIX)}
    seen = {t["target_id"] for t in db.select_all("status_log", "target_id,target_type") if t["target_type"] == "facility"}
    added = skipped = 0
    try:
        todo: list[tuple[dict, str]] = []
        for path, kind in KINDS.items():
            page, total, count = 1, None, 0
            while total is None or (page - 1) * PAGE < total:
                rows, total = _items(fetcher.get(f"{BASE}/{path}", {"PageNo": page, "numOfrows": PAGE, "serviceKey": key},
                                                 kind="api").text)
                if not rows:
                    break
                count += len(rows)
                todo += [(r, kind) for r in rows if r.get("seq") and n.coords(r.get("gpsY"), r.get("gpsX"))]
                page += 1
            print(f"  {kind}: 전국 {count}곳")
        left = [(r, k) for r, k in todo if f"{PREFIX}{r['seq']}" not in done and f"{PREFIX}{r['seq']}" not in seen]
        print(f"좌표가 수도권 범위인 시설 {len(todo)}곳, 이미 넣은 것 {len(done)}곳, 넣지 않기로 본 것 {len(seen)}곳, "
              f"남은 것 {len(left)}곳 (이번에 {min(len(left), args.limit)}곳)")
        if args.dry_run:
            return 0
        places, spots, passed = [], [], []
        for row, kind in left[: args.limit]:
            detail, _ = _items(fetcher.get(f"{BASE}/detail", {"seq": row["seq"], "serviceKey": key}, kind="api").text)
            made = facility(row, kind, detail[0] if detail else {})
            if made:
                places.append(made[0])
                spots.append(made[1])
            else:                                # 수도권 밖이거나 시설 이름이 아님: 다음에 다시 부르지 않게 적어 둔다
                passed.append({"target_type": "facility", "target_id": f"{PREFIX}{row['seq']}",
                               "to_state": "skipped", "basis": "수도권의 시군구를 정할 수 없거나 시설 이름이 아님",
                               "decided_by": "rule"})
            if len(places) >= 100:
                db.upsert("spot", spots, "id")
                db.upsert("place", places, "id")
                added += len(places)
                places, spots = [], []
        db.upsert("spot", spots, "id")
        db.upsert("place", places, "id")
        added += len(places)
        skipped = len(passed)
        if passed:
            db.upsert_plain("status_log", passed)
    finally:
        fetcher.close()
    print(f"끝. 장소와 관심 장소로 넣은 시설 {added}곳, 넣지 않은 것 {skipped}곳")
    return 0


if __name__ == "__main__":
    sys.exit(main())
