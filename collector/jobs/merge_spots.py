"""관심 장소(spot)를 건물·공원 단위로 합친다 (무료, DB 만 읽고 씀).

사용: python -m collector.jobs.merge_spots [--dry-run]

행사 상세의 장소는 공지 표기 그대로 두고, 지도 표시와 관심 장소로 쓰는 단위만 합친다.
- 바로 합치는 것 (이름으로 대표가 분명한 것)
  ① 도로명주소가 같고, 이름이 모두 가장 짧은 이름으로 시작한다 ('세종문화회관', '세종문화회관 미술관').
  ② 다른 관심 장소의 이름으로 시작하고 300m 안에 있다 ('갤러리현대 신관' → '갤러리현대').
- 사람이 정하는 것: 도로명주소는 같은데 이름이 서로 다른 묶음 ('서울광장', '서울도서관').
  운영 화면의 과제(종류 merge_approval)로 올리고, '끝냄'으로 닫힌 묶음만 다음 실행에서 합친다. '건너뜀'은 따로 둔다는 뜻이다.
  행사가 열렸거나 고른 사람이 있는 관심 장소가 둘 이상인 묶음만 묻는다. 아닌 묶음의 과제는 보류(건너뜀 + deferred)로 닫아 두고,
  나중에 그런 관심 장소가 둘 이상이 되면 다시 연다. '따로'로 정한 짝은 묶음에 관심 장소가 새로 들어와도 다시 묻지 않는다.
  (2026-12-24 사용자 결정: 주소가 같아도 이름이 다른 시설은 따로 둔다. 그날 물은 20개 묶음을 모두 '따로'로 닫았다.)
- 합쳐지는 쪽: 이름은 대표의 '다른 이름'으로 남기고, 장소·항목·후보·제안·고른 사람을 대표로 옮긴 뒤
  상태를 merged 로 바꾼다(지우지 않는다). 등급은 높은 쪽을 따른다.
- 0007_spot_merge.sql 이 적용되어 있어야 한다. 아니면 아무것도 바꾸지 않고 멈춘다.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import re
from collections import Counter
from functools import lru_cache

from collector.common import config, db

_PAREN = re.compile(r"\s*(\([^)]*\)|\[[^\]]*\])\s*")
_ROAD = re.compile(r"([가-힣0-9]+(?:로|길)(?:\s?\d+번?길)?)\s*(\d+(?:-\d+)?)")
_GRADE = {"상": 3, "중": 2, "하": 1}
NEAR_M = 300


@lru_cache(maxsize=None)
def core(name: str | None) -> str:
    """견줄 때 쓰는 이름: 괄호·꺾쇠 안과 빈칸을 뺀다 ('예술의전당 [서울]' → '예술의전당')."""
    return "".join(_PAREN.sub(" ", name or "").split()).lower()


def building(address: str | None) -> tuple[str, str] | None:
    """도로명과 건물 번호. 층·호·건물 이름은 보지 않는다."""
    m = _ROAD.search(address or "")
    return (m.group(1).replace(" ", ""), m.group(2)) if m else None


def meters(a: dict, b: dict) -> float:
    return math.hypot((a["lat"] - b["lat"]) * 111_000, (a["lng"] - b["lng"]) * 88_000)


def plan(spots: list[dict], homes: dict[str, dict]) -> tuple[dict[str, str], list[list[str]]]:
    """(바로 합칠 것 {합쳐지는 id: 대표 id}, 사람이 정할 묶음 [[id, …], …]). homes 는 spot id → 그 관심 장소의 장소 행."""
    by_id = {s["id"]: s for s in spots}
    parent: dict[str, str] = {}

    groups: dict[tuple, list[str]] = {}
    for s in spots:
        key = building((homes.get(s["id"]) or {}).get("address"))
        if key:
            groups.setdefault((s["region_id"], *key), []).append(s["id"])

    ask = []
    for ids in groups.values():
        if len(ids) < 2:
            continue
        # 대표는 이름이 가장 짧은 곳. 견주는 이름이 같으면 괄호가 덜 붙은 표기를 앞세운다.
        ids = sorted(ids, key=lambda i: (len(core(by_id[i]["name"])), len(by_id[i]["name"]), i))
        head = core(by_id[ids[0]]["name"])
        if len(head) >= 2 and all(core(by_id[i]["name"]).startswith(head) for i in ids):
            parent.update({i: ids[0] for i in ids[1:]})            # ①
        else:
            ask.append(ids)

    by_region: dict[str, list[dict]] = {}
    for s in spots:
        by_region.setdefault(s["region_id"], []).append(s)
    for s in spots:                                                # ②
        if s["id"] in parent or s["id"] not in homes or not homes[s["id"]].get("lat"):
            continue
        mine = core(s["name"])
        near = [p for p in by_region[s["region_id"]]
                if p["id"] != s["id"] and len(core(p["name"])) >= 4 and mine != core(p["name"])
                and mine.startswith(core(p["name"])) and (homes.get(p["id"]) or {}).get("lat")
                and meters(homes[s["id"]], homes[p["id"]]) <= NEAR_M]
        if near:
            parent[s["id"]] = min(near, key=lambda p: (len(core(p["name"])), len(p["name"]), p["id"]))["id"]

    def root(i: str) -> str:
        seen = set()
        while i in parent and i not in seen:
            seen.add(i)
            i = parent[i]
        return i

    auto = {i: root(i) for i in parent if root(i) != i}
    # 바로 합쳐진 것을 뺀 뒤에도 둘 이상 남는 묶음만 사람에게 묻는다.
    ask = [sorted({auto.get(i, i) for i in ids}) for ids in ask]
    return auto, [ids for ids in ask if len(ids) > 1]


def group_key(ids: list[str]) -> str:
    return hashlib.sha1("|".join(sorted(ids)).encode()).hexdigest()[:16]


def apart_pairs(tasks) -> set[frozenset]:
    """'따로'로 닫은 과제(보류가 아닌 건너뜀) 안의 관심 장소 짝. 묶음에 새 관심 장소가 들어와도 이 짝은 다시 묻지 않는다."""
    out: set[frozenset] = set()
    for t in tasks:
        r = t.get("result") or {}
        if t["status"] == "skipped" and not r.get("deferred"):
            ids = sorted(set(r.get("spots") or []))
            out |= {frozenset((a, b)) for k, a in enumerate(ids) for b in ids[k + 1:]}
    return out


def worth_asking(ids: list[str], live: set[str], apart: set[frozenset]) -> bool:
    """사람에게 물을 만한 묶음인가: 행사가 열렸거나 고른 사람이 있는 관심 장소(live) 가운데 아직 정하지 않은 짝이 있다."""
    xs = sorted({i for i in ids if i in live})
    return any(frozenset((a, b)) not in apart for k, a in enumerate(xs) for b in xs[k + 1:])


def pick_parent(ids: list[str], by_id: dict[str, dict], events: Counter) -> str:
    """사람이 합치기로 한 묶음의 대표: 행사가 많은 곳, 고른 사람이 많은 곳, 이름이 짧은 곳 순."""
    return min(ids, key=lambda i: (-events[i], -(by_id[i].get("registrant_count") or 0), len(by_id[i]["name"]), i))


def merge(child: dict, parent: dict) -> None:
    table = db.client().table
    names = [parent["name"], *(parent.get("aliases") or [])]
    extra = [n for n in [child["name"], *(child.get("aliases") or [])] if n not in names]
    grade = max(parent["grade"], child["grade"], key=lambda g: _GRADE.get(g, 0))
    parent["aliases"], parent["grade"] = [*(parent.get("aliases") or []), *dict.fromkeys(extra)], grade
    table("spot").update({"aliases": parent["aliases"], "grade": grade}).eq("id", parent["id"]).execute()
    for name in ("place", "item", "candidate", "spot_request"):
        table(name).update({"spot_id": parent["id"]}).eq("spot_id", child["id"]).execute()
    for row in table("user_spot").select("user_id,notify").eq("spot_id", child["id"]).execute().data:
        table("user_spot").upsert({"user_id": row["user_id"], "spot_id": parent["id"], "notify": row["notify"]},
                                  on_conflict="user_id,spot_id", ignore_duplicates=True).execute()
    table("user_spot").delete().eq("spot_id", child["id"]).execute()
    table("search_query_stat").delete().eq("spot_id", child["id"]).execute()       # 검색 통계는 대표 것만 쓴다
    table("spot").update({"status": "merged", "merged_into": parent["id"]}).eq("id", child["id"]).execute()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    config.load_env()

    try:
        db.client().table("spot").select("merged_into").limit(1).execute()
        ready = True
    except Exception:                                              # 칸이 없으면 PostgREST 가 오류를 낸다
        ready = False

    spots = [s for s in db.select_all("spot", "id,name,region_id,type,aliases,grade,status,registrant_count")
             if s["status"] == "active" and s["type"] != "지역"]
    by_id = {s["id"]: s for s in spots}
    homes: dict[str, dict] = {}
    for p in db.select_all("place", "id,spot_id,address,lat,lng"):
        if p["spot_id"] in by_id and (p["id"] == p["spot_id"] or p["spot_id"] not in homes):
            homes[p["spot_id"]] = p
    rows_ = [r for r in db.select_all("item", "spot_id,state,category") if r["spot_id"] and r["category"] != "benefit"]
    events = Counter(r["spot_id"] for r in rows_ if r["state"] == "active")
    ever = Counter(r["spot_id"] for r in rows_ if r["state"] != "hidden")

    live = {i for i in by_id if ever[i] or by_id[i].get("registrant_count")}
    auto, ask = plan(spots, homes)

    tasks = {t["target_id"]: t for t in db.select_all("review_task", "id,target_id,status,result", kind="merge_approval")
             if t.get("target_id")}
    apart = apart_pairs(tasks.values())
    matters = lambda ids: worth_asking(ids, live, apart)
    approved = {}
    for t in tasks.values():
        ids = [i for i in (t.get("result") or {}).get("spots", []) if i in by_id and i not in auto]
        if t["status"] == "done" and len(ids) > 1:
            top = pick_parent(ids, by_id, events)
            approved.update({i: top for i in ids if i != top})
    new_tasks = [ids for ids in ask if group_key(ids) not in tasks and matters(ids)]
    group_of = lambda t: [i for i in (t.get("result") or {}).get("spots", []) if i in by_id]
    defer = [t for t in tasks.values() if t["status"] == "open" and not matters(group_of(t))]
    reopen = [t for t in tasks.values() if t["status"] == "skipped" and (t.get("result") or {}).get("deferred")
              and matters(group_of(t))]

    print(f"바로 합치는 관심 장소 {len(auto)}곳 (대표 {len(set(auto.values()))}곳), "
          f"승인되어 합치는 것 {len(approved)}곳, 새로 묻는 묶음 {len(new_tasks)}개, "
          f"보류하는 과제 {len(defer)}개, 다시 여는 과제 {len(reopen)}개")
    for child, top in list(auto.items())[:40]:
        print(f"    {by_id[child]['name']} → {by_id[top]['name']}")
    if args.dry_run:
        for ids in new_tasks[:15]:
            print("    묻기:", " / ".join(by_id[i]["name"] for i in ids))
        return 0
    if not ready:
        print("0007_spot_merge.sql 이 아직 적용되지 않아 아무것도 바꾸지 않았습니다.")
        return 1

    for child, top in {**auto, **approved}.items():
        merge(by_id[child], by_id[top])
    rows = [{"kind": "merge_approval", "target_type": "spot_group", "target_id": group_key(ids),
             "title": "같은 주소의 관심 장소 합치기: " + " / ".join(by_id[i]["name"] for i in ids)[:180],
             "result": {"spots": ids, "region": by_id[ids[0]]["region_id"]}} for ids in new_tasks]
    for part in db.chunks(rows, 100):
        db.client().table("review_task").insert(part).execute()
    from collector.pipeline import manual
    for t in defer:
        manual.close_task(t, "skipped", None, {"deferred": True,
                                               "note": "행사가 열렸거나 고른 사람이 있는 관심 장소가 둘 이상이 되면 다시 묻는다"})
    for t in reopen:
        db.client().table("review_task").update({"status": "open", "done_at": None,
                                                 "result": {**t["result"], "deferred": False}}).eq("id", t["id"]).execute()
    print(f"합친 관심 장소 {len(auto) + len(approved)}곳, 운영 화면에 올린 묶음 {len(rows)}개, "
          f"보류한 과제 {len(defer)}개, 다시 연 과제 {len(reopen)}개")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
