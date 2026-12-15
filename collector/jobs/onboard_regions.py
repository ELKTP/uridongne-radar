"""새 지역의 첫 조사 (유료: 지역 하나에 검색 3~12회, 약 0.1~0.4달러).

    python -m collector.jobs.onboard_regions --dry-run    무엇을 할지만 보여 준다
    python -m collector.jobs.onboard_regions

거주 지역이나 관심 지역으로 고른 사람이 처음 생긴 지역을 찾아, 등급별 주기를 기다리지 않고 바로 탐색한다
(2026-12-03 사용자 결정). 지역마다 한 번만 한다. 그 뒤로는 정기 탐색이 주기대로 이어 간다.

하는 일
 1. 그 지역 전체를 가리키는 spot 을 만든다 (예: '서울 중구'. 등급 하 = 주 1회).
 2. 서울이면, 그 구의 문화공간 가운데 지금 행사가 2건 이상 열리는 곳을 3곳까지 spot 으로 더한다
    (서울시 문화공간 정보 API. 기관이 등록한 시설 이름이라 지어낸 장소가 섞이지 않는다).
 3. 만든 spot 을 바로 탐색하고 판정한다.
 4. 운영자가 나중에 볼 수 있게 '새 지역 탐색을 시작함' 과제를 남긴다.
누가 그 지역을 골랐는지는 어디에도 남기지 않는다. 고른 사람이 있다는 사실만 쓴다.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter

from collector.common import config, db, regions
from collector.jobs import discover_web, judge_candidates
from collector.pipeline.extract import squash
from collector.sources._fetch import api_fetcher, seoul_rows

MAX_FACILITIES = 3
# 다른 시·도에도 같은 이름이 있어, 앞의 시·도 이름 없이는 쓰지 않는 이름
AMBIGUOUS = {"중구", "강서구", "동구", "서구", "남구", "북구", "광주시"}
LONG = {"서울": ("서울시", "서울특별시"), "경기": ("경기도",), "인천": ("인천시", "인천광역시")}


def area_spot(region: dict) -> dict:
    """지역 전체를 가리키는 spot. 이름은 '서울 중구' 처럼 시·도를 붙여 다른 도시와 섞이지 않게 한다."""
    head, local = region["name"].split(" ", 1)
    aliases = [f"{h} {local}" for h in LONG.get(head, ())] + ([] if local in AMBIGUOUS else [local])
    return {"id": f"{region['id']}-area", "region_id": region["id"], "name": region["name"],
            "aliases": aliases, "type": "지역", "grade": "하", "status": "active"}


def facility_spots(region: dict, facilities: list[dict], place_names: list[str]) -> list[dict]:
    """그 구의 문화공간 가운데 지금 행사가 많은 곳. place_names 는 진행·예정 행사의 장소 이름들(행사마다 하나)."""
    local = region["name"].split(" ", 1)[1]
    counts: Counter = Counter()
    for f in facilities:
        name = " ".join((f.get("FAC_NAME") or "").split())
        if (f.get("GNGU") or "").strip() != local or len(squash(name)) < 3:
            continue
        hits = sum(squash(name) in squash(p) for p in place_names)
        if hits >= 2:
            counts[name] = hits
    return [{"id": f"{region['id']}-f{i + 1}", "region_id": region["id"], "name": name, "aliases": [],
             "type": "문화시설", "grade": "하", "status": "active"}
            for i, (name, _) in enumerate(counts.most_common(MAX_FACILITIES))]


def busy_spots(spots: list[dict], place_names: list[str], at_least: int = 2) -> list[dict]:
    """이미 있는 spot 가운데 지금 행사가 at_least 건 이상 열리는 곳을 MAX_FACILITIES 곳까지."""
    counts = Counter()
    for s in spots:
        key = squash(s["name"])
        hits = sum(key in squash(p) for p in place_names) if len(key) >= 3 else 0
        if hits >= at_least:
            counts[s["id"]] = hits
    by_id = {s["id"]: s for s in spots}
    return [by_id[i] for i, _ in counts.most_common(MAX_FACILITIES)]


def wanted_regions() -> set[str]:
    """누군가 거주 지역이나 관심 지역으로 고른 지역."""
    out: set[str] = set()
    for p in db.select_all("profile", "home_dong,regions"):
        out |= {r for r in [p.get("home_dong"), *(p.get("regions") or [])] if r}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max-regions", type=int, default=3, help="한 번 실행에 새로 여는 지역 수")
    ap.add_argument("--thin", type=int, default=0,
                    help="고른 사람이 없어도, 진행·예정 행사가 이 수보다 적은 경기·인천 지역을 함께 연다 (0 이면 끔)")
    args = ap.parse_args()
    config.load_env()
    table = db.client().table

    all_regions = {r["id"]: r for r in db.select_all("region", "id,name,status") if "-" in r["id"]}
    done = {s["region_id"] for s in db.select_all("spot", "id,region_id") if s["id"].endswith("-area")}
    todo = sorted(r for r in wanted_regions() if r in all_regions and r != regions.PILOT and r not in done)
    print(f"처음 고른 사람이 생긴 지역 {len(todo)}곳: {[all_regions[r]['name'] for r in todo]}")
    if args.thin:
        live = Counter(r["region_id"] for r in db.select_all("item", "region_id,state,category")
                       if r["state"] in ("active", "changed") and r["category"] != "benefit")
        thin = sorted((r for r in all_regions if r.startswith(("gyeonggi-", "incheon-")) and r not in done
                       and r not in todo and live[r] < args.thin), key=lambda r: live[r])
        print(f"행사가 {args.thin}건보다 적은 경기·인천 지역 {len(thin)}곳: {[all_regions[r]['name'] for r in thin]}")
        todo += thin
    todo = todo[: args.max_regions]
    if not todo:
        return 0

    facilities: list[dict] = []
    if any(r.startswith("seoul-") for r in todo) and not args.dry_run:
        fetcher = api_fetcher("api-seoul-culture-event")
        try:
            facilities = seoul_rows(fetcher, "culturalSpaceInfo")
        except Exception as e:                  # 시설 목록을 못 받아도 지역 전체 탐색은 한다
            print("문화공간 목록을 받지 못함:", type(e).__name__)
        finally:
            fetcher.close()

    failed = 0
    for rid in todo:
        region = all_regions[rid]
        rows = table("item").select("place_text").eq("region_id", rid).in_("state", ["active", "changed"]) \
            .neq("category", "benefit").execute().data
        texts = [r["place_text"] or "" for r in rows]
        # 문화시설 목록에서 온 spot(kc-)이 이 지역에 있으면 그 가운데 지금 행사가 많은 곳을 쓴다(수도권 어디서나 된다).
        local = db.select_all("spot", "id,name", region_id=rid, status="active")
        busy = busy_spots([s for s in local if s["id"].startswith(("kc-", "ta-", "pl-"))], texts)
        made = [area_spot(region)] + ([] if busy else facility_spots(region, facilities, texts))
        spots = made + busy
        print(f"[{region['name']}] spot {len(spots)}곳: {[s['name'] for s in spots]} "
              f"(검색 {len(spots) * 3}회, 예상 비용 최대 ${len(spots) * 3 * 0.03:.2f})")
        if args.dry_run:
            continue
        db.upsert("spot", made, "id")
        table("review_task").insert({
            "kind": "spot_approval", "target_type": "region", "target_id": rid,
            "title": f"새 지역 탐색을 시작함: {region['name']} (spot {len(spots)}곳을 자동으로 만듦. 빼거나 더할 곳 확인)",
            "result": {"spots": [s["name"] for s in spots]}}).execute()
        for s in spots:                         # 주기를 기다리지 않고 바로 탐색한다
            failed += discover_web.main(["--spot", s["id"], "--force"])
    if not args.dry_run:
        judge_candidates.run()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
