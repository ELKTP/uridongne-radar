"""행사가 여러 건 열리는 장소를 관심 장소(spot)와 잇는다 (무료, DB 만 읽고 씀).

사용: python -m collector.jobs.promote_places [--dry-run] [--min N]

공공 API 가 좌표와 함께 준 장소 가운데 관심 장소에 속하지 않은 곳이 많다. 그런 곳의 행사는 관심 장소 화면에 나오지 않는다.
- 같은 지역의 관심 장소 이름이 장소 이름에 글자 그대로 들어 있으면('국립극장 해오름극장' ⊃ '국립극장') 그 관심 장소에 잇는다.
  세 글자 이름('운현궁')은 장소 이름의 첫 낱말과 같을 때만 잇는다('운현궁 노락당').
- 어디에도 속하지 않고, 행사가 한 번이라도(끝난 것 포함) N건(기본 1) 이상 열렸으면 새 관심 장소로 올린다.
  이름은 건물 단위로 다듬는다('서울공예박물관 전시3동 1층 교육실' → '서울공예박물관'). 같은 건물의 다른 공간은 방금 만든 것에 잇는다.
  등급은 하. id 는 'pl-…' 이고, 고른 사람이 생기거나 등급을 올리기 전에는 탐색하지 않는다(web_search.explored).
- 이름이 장소 이름답지 않은 것('온라인', '○○ 앞', 길 안내가 섞인 표기)은 올리지 않는다.
- 지우는 것은 없다. 마지막에 항목의 빈 관심 장소 칸을 채운다(store.link_spots).
"""

from __future__ import annotations

import argparse
import re
from collections import Counter

from collector.common import config, db

_NOISE = re.compile(r"온라인|비대면|미정|추후|[>\[\]/,]|앞$|입구$|일대|출구|집결|주차|\d층")
_PAREN = re.compile(r"\s*(\([^)]*\)|\[[^\]]*\])\s*")
_TYPES = [("도서관", "도서관"), ("박물관", "박물관"), ("미술관", "미술관"), ("갤러리", "미술관"),
          ("공원", "공원"), ("숲", "공원"), ("정원", "공원"),
          ("극장", "공연장"), ("홀", "공연장"), ("아트센터", "공연장"), ("씨어터", "공연장"), ("공연장", "공연장")]


# 건물 안의 세부 공간을 가리키는 낱말 ('2층', '전시3동', '교육실', '일원'). 이 낱말부터는 건물 이름이 아니다.
_ROOM = re.compile(r"^(\d+|\S*\d+(층|동|관|호)|\S*(교육실|강의실|세미나실|회의실|전시실|체험실|다목적실|강당|로비|교실|라운지)|일원|일대)$")


def squash(text: str | None) -> str:
    return "".join((text or "").split()).lower()


def core(text: str | None) -> str:
    """견줄 때 쓰는 이름: 괄호·꺾쇠 안과 빈칸을 뺀다 ('예술의전당 [서울]' → '예술의전당')."""
    return squash(_PAREN.sub(" ", text or ""))


def building_name(place_name: str) -> str:
    """'서울공예박물관 전시3동 1층 교육실' → '서울공예박물관'. 세부 공간 낱말이 없으면 괄호만 뺀 이름."""
    words = _PAREN.sub(" ", place_name or "").split()
    cut = next((i for i, w in enumerate(words) if i > 0 and _ROOM.match(w)), len(words))
    return " ".join(words[:cut])


def spot_name(place_name: str) -> str | None:
    """관심 장소 이름으로 쓸 수 있는 표기면 건물 단위로 다듬어 돌려준다."""
    name = building_name(place_name)
    if not 3 <= len(name) <= 20 or _NOISE.search(name):
        return None
    return name


def spot_type(name: str) -> str:
    return next((kind for word, kind in _TYPES if word in name), "문화시설")


def parent_spot(place_name: str, spots: list[dict]) -> dict | None:
    """장소 이름에 이름이 통째로 들어 있는 관심 장소. 여럿이면 이름이 가장 긴 것.
    세 글자 이름('운현궁')은 장소 이름의 첫 낱말과 같을 때만 ('운현궁 노락당'은 잇고 '서울숲속도서관'은 잇지 않는다)."""
    where = core(place_name)
    first = core((_PAREN.sub(" ", place_name or "").split() or [""])[0])
    hits = [s for s in spots if (len(core(s["name"])) >= 4 and core(s["name"]) in where)
            or (len(core(s["name"])) == 3 and core(s["name"]) == first)]
    return max(hits, key=lambda s: len(core(s["name"]))) if hits else None


def plan(places: list[dict], spots: list[dict], counts: Counter, minimum: int) -> tuple[list[tuple], list[tuple]]:
    """(기존 관심 장소에 이을 것 [(place, spot)], 새로 올릴 것 [(place, spot 행)])."""
    by_region: dict[str, list[dict]] = {}
    for s in spots:
        if s["type"] != "지역":
            by_region.setdefault(s["region_id"], []).append(s)
    link, make = [], []
    for p in places:
        if p["spot_id"] or not p["lat"] or "-" not in p["region_id"] or not counts[p["id"]]:
            continue
        parent = parent_spot(p["name"], by_region.get(p["region_id"], []))
        if parent:
            link.append((p, parent))
            continue
        name = spot_name(p["name"])
        if name and counts[p["id"]] >= minimum:
            spot = {"id": f"pl-{p['id']}", "region_id": p["region_id"], "name": name, "aliases": [],
                    "type": spot_type(name), "site": None, "hashtags": [], "grade": "하", "status": "active"}
            make.append((p, spot))
            by_region.setdefault(p["region_id"], []).append(spot)      # 같은 곳의 세부 공간은 방금 만든 것에 잇는다
    return link, make


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--min", type=int, default=1)
    args = ap.parse_args()
    config.load_env()

    # 한 번이라도 행사가 열린 장소를 센다 (끝난 행사 포함, 내린 것은 빼고).
    counts = Counter(r["place_id"] for r in db.select_all("item", "place_id,state,category")
                     if r["place_id"] and r["state"] != "hidden" and r["category"] != "benefit")
    places = sorted(db.select_all("place", "id,name,region_id,lat,lng,spot_id"), key=lambda p: -counts[p["id"]])
    spots = [s for s in db.select_all("spot", "id,name,region_id,type,status") if s["status"] == "active"]
    link, make = plan(places, spots, counts, args.min)

    print(f"기존 관심 장소에 잇는 장소 {len(link)}곳 (행사 {sum(counts[p['id']] for p, _ in link)}건), "
          f"새 관심 장소 {len(make)}곳 (행사 {sum(counts[p['id']] for p, _ in make)}건)")
    for p, s in make[:60]:
        print(f"    새로: {p['region_id']} {s['name']} [{s['type']}] 행사 {counts[p['id']]}건")
    if args.dry_run:
        for p, s in link[:25]:
            print(f"    잇기: {p['name']} → {s['name']}")
        return 0

    from collector.pipeline import store
    db.upsert("spot", [s for _, s in make], "id")
    table = db.client().table("place")
    for p, s in [*link, *make]:
        table.update({"spot_id": s["id"]}).eq("id", p["id"]).execute()
    print(f"항목에 관심 장소를 채운 건수 {store.link_spots()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
