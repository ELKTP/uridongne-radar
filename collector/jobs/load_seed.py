"""감시 목록, spot, 지역을 DB 에 적재한다. 여러 번 실행해도 결과가 같다.

실행: python -m collector.jobs.load_seed
외부 요청을 하지 않는다. 시드 파일을 읽어 DB 에 쓴다.
수집이 남긴 값(마지막 수집 시각, robots 확인 결과)은 덮어쓰지 않는다.
"""

from __future__ import annotations

import sys

import yaml

from collector.common import config, db, regions
from collector.jobs.check_registry import check

REGIONS = [
    *regions.rows(),                 # 서울 25개 자치구. 시범 지역은 종로구
    # 혜택의 범위 구분용. 전국·광역 단위의 공공 API 항목이 여기에 속한다.
    {"id": "seoul", "name": "서울특별시", "status": "running"},
    {"id": "kr", "name": "전국", "status": "running"},
]


def main() -> int:
    problems, summary = check()
    if problems:
        for p in problems:
            print("문제:", p)
        return 1

    db.upsert("region", REGIONS, "id")

    registry = yaml.safe_load((config.SEED_DIR / "registry.yaml").read_text(encoding="utf-8"))
    sources = [{
        "id": s["id"],
        "region_id": registry["region"],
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
    } for s in registry["sources"]]
    db.upsert("source", sources, "id")

    spots_file = yaml.safe_load((config.SEED_DIR / "spots.yaml").read_text(encoding="utf-8"))
    spots = [{
        "id": s["id"],
        "region_id": spots_file["region"],
        "name": s["name"],
        "aliases": s.get("aliases") or [],
        "type": s.get("type"),
        "site": s.get("site"),
        "hashtags": s.get("hashtags") or [],
        "grade": s["grade"],
        "status": s["status"],
        "dong": s.get("dong"),
    } for s in spots_file["spots"]]
    db.upsert("spot", spots, "id")

    rate = summary["rate"]
    db.client().table("region").update({"path_rate": rate}).eq("id", registry["region"]).execute()
    print(f"지역 {len(REGIONS)}곳, 감시 목록 {len(sources)}곳, spot {len(spots)}곳 적재. "
          f"경로 지정률 {rate:.0%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
