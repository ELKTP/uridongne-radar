"""감시 목록, spot, 지역을 DB 에 적재한다. 여러 번 실행해도 결과가 같다.

실행: python -m collector.jobs.load_seed
외부 요청을 하지 않는다. 시드 파일을 읽어 DB 에 쓴다.
수집이 남긴 값(마지막 수집 시각, robots 확인 결과)은 덮어쓰지 않는다.

시범 지역(종로구)은 registry.yaml·spots.yaml 에, 그 밖의 지역은 regions/<지역 id>.yaml 에 있다.
지역 파일의 promote 는 이미 있는 spot(문화시설 목록에서 온 곳 등)을 새로 만들지 않고 등급만 올린다.
"""

from __future__ import annotations

import sys

from collector.common import db, regions
from collector.jobs.check_registry import all_promotes, all_sources, all_spots, check, region_files

REGIONS = [
    *regions.rows(),                 # 수도권의 시군구. 시범 지역은 종로구
    *regions.province_rows(),
    # 혜택의 범위 구분용. 전국·광역 단위의 공공 API 항목이 여기에 속한다.
    {"id": "kr", "name": "전국", "status": "running"},
]


def region_rows(started: set[str]) -> list[dict]:
    """region 표의 행. started(지역 시드 파일이 있는 곳)는 탐색을 시작한 지역이므로 running 으로 올린다."""
    return [{**r, "status": "running"} if r["id"] in started and r["status"] in ("building", "waiting") else r
            for r in REGIONS]


def source_rows(sources: list[dict]) -> list[dict]:
    return [{
        "id": s["id"],
        "region_id": s["region"],
        "group_name": s["group"],
        "org": s["org"],
        "name": s["name"],
        "url": s.get("url"),
        "url_checked": bool(s.get("url_checked")),
        "paths": s["path"],
        "path_now": s["path_now"],
        "cadence": s.get("cadence"),
        "run_env": s["env"],
        "automate_at": s.get("automate_at"),
        "status": "running" if s.get("url") or s["env"] == "human" else "url_unknown",
        "notes": s.get("notes"),
    } for s in sources]


def spot_rows(spots: list[dict]) -> list[dict]:
    return [{
        "id": s["id"],
        "region_id": s["region"],
        "name": s["name"],
        "aliases": s.get("aliases") or [],
        "type": s.get("type"),
        "site": s.get("site"),
        "hashtags": s.get("hashtags") or [],
        "grade": s["grade"],
        "status": s["status"],
        "dong": s.get("dong"),
    } for s in spots]


def promote_targets(promotes: list[dict], existing: list[dict]) -> tuple[list[tuple[str, str]], list[str]]:
    """등급을 올릴 (spot id, 등급) 과 찾지 못한 이름. 같은 지역에서 이름이 글자 그대로 같은 spot 을 찾는다.
    이름이 같은 곳이 여럿이면 운영자가 만든 곳(kc- 가 아닌 곳)을, 그다음에는 id 가 앞선 곳을 고른다."""
    by_name: dict[tuple[str, str], list[str]] = {}
    for s in existing:
        by_name.setdefault((s["region_id"], s["name"]), []).append(s["id"])
    found, missing = [], []
    for p in promotes:
        ids = sorted(by_name.get((p["region"], p["name"]), []), key=lambda i: (i.startswith(("kc-", "ta-", "pl-")), i))
        if ids:
            found.append((ids[0], p["grade"]))
        else:
            missing.append(f"{p['region']} {p['name']}")
    return found, missing


def main() -> int:
    problems, summary = check()
    if problems:
        for p in problems:
            print("문제:", p)
        return 1

    db.upsert("region", region_rows({f["region"] for f in region_files()}), "id")

    sources = source_rows(all_sources())
    db.upsert("source", sources, "id")

    spots = spot_rows(all_spots())
    db.upsert("spot", spots, "id")

    table = db.client().table
    found, missing = promote_targets(all_promotes(), db.select_all("spot", "id,region_id,name"))
    for spot_id, grade in found:
        table("spot").update({"grade": grade}).eq("id", spot_id).execute()
    for name in missing:
        print("등급을 올릴 spot 을 찾지 못함:", name)

    rate = summary["rate"]
    for region_id in summary["regions"]:
        table("region").update({"path_rate": rate}).eq("id", region_id).execute()
    print(f"지역 {len(REGIONS)}곳, 감시 목록 {len(sources)}곳, spot {len(spots)}곳 적재, "
          f"등급 올림 {len(found)}곳. 경로 지정률 {rate:.0%}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
