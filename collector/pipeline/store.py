"""항목 초안을 DB 에 넣는다.

- 같은 글을 다시 처리해도 중복이 생기지 않는다 (출처와 고유 번호, 주소와 본문 해시로 판별).
- 항목은 삭제하지 않는다. 종료되면 만료로 바꾼다.
- '내림(hidden)'과 '취소(cancelled)' 상태는 수집이 덮어쓰지 않는다.
"""

from __future__ import annotations

import uuid
from datetime import date

from collector.common import config, db

KEEP_STATES = {"hidden", "cancelled"}


def _jsonable(row: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, date) else v) for k, v in row.items()}


def spots_of_places(place_ids: list[str]) -> dict[str, str]:
    """장소 번호 → 그 장소가 속한 관심 장소 번호. 관심 장소에 속하지 않은 장소는 빠진다."""
    out: dict[str, str] = {}
    for part in db.chunks(place_ids, 100):
        for p in db.client().table("place").select("id,spot_id").in_("id", part).execute().data:
            if p["spot_id"]:
                out[p["id"]] = p["spot_id"]
    return out


def link_spots() -> int:
    """이미 들어 있는 항목 가운데 장소는 있는데 관심 장소가 비어 있는 것을 채운다. 채운 건수를 돌려준다."""
    rows = [r for r in db.select_all("item", "id,place_id,spot_id") if r["place_id"] and not r["spot_id"]]
    spot_of = spots_of_places(sorted({r["place_id"] for r in rows}))
    done = 0
    for r in rows:
        if spot_of.get(r["place_id"]):
            db.client().table("item").update({"spot_id": spot_of[r["place_id"]]}).eq("id", r["id"]).execute()
            done += 1
    return done


def save_drafts(source_id: str, drafts: list[dict]) -> dict:
    """한 출처의 항목 초안 전체를 저장하고 건수를 돌려준다."""
    now = config.now_kst().isoformat(timespec="seconds")
    today = config.today_kst()

    # 한 번의 수집 안에서 고유 번호가 겹치면 뒤의 것을 쓴다.
    by_ext = {d["external_id"]: d for d in drafts}
    drafts = list(by_ext.values())

    existing = {r["external_id"]: r for r in
                db.select_all("item", "id,external_id,state", source_id=source_id)}

    places = {d["_place"]["id"]: d["_place"] for d in drafts if d["_place"]}
    db.upsert("place", places.values(), "id")
    spot_of = spots_of_places(list(places))

    # 모델이나 사람이 채운 칸. 다시 수집해도 지우지 않는다.
    filled: dict[str, dict[str, set]] = {}
    old_ids = [o["id"] for o in existing.values()]
    for part in db.chunks(old_ids, 100):
        for e in (db.client().table("field_evidence").select("item_id,field,method")
                  .in_("item_id", part).in_("method", ["model", "human"]).execute().data):
            filled.setdefault(e["item_id"], {}).setdefault(e["method"], set()).add(e["field"])

    items, links, details, raws = [], [], [], []
    kept_details: set[str] = set()
    new_count = kept = 0
    for d in drafts:
        old = existing.get(d["external_id"])
        if old and old["state"] in KEEP_STATES:
            kept += 1
            continue
        item_id = old["id"] if old else str(uuid.uuid4())
        new_count += 0 if old else 1
        row = {k: v for k, v in d.items() if not k.startswith("_")}
        row.update(id=item_id, place_id=d["_place"]["id"] if d["_place"] else None,
                   last_verified_at=now, updated_at=now)
        if d["_place"] and not row.get("spot_id") and spot_of.get(d["_place"]["id"]):
            row["spot_id"] = spot_of[d["_place"]["id"]]      # 장소가 관심 장소에 속하면 항목도 그 관심 장소에 붙인다
        if not old:
            # 처음 들어올 때 이미 끝난 항목은 최초 구축분으로 표시한다.
            row["from_backfill"] = bool(d.get("end_date") and d["end_date"] < today)
        keep = protected(row, filled.get(item_id, {}))
        for name in keep:
            row.pop(name, None)
        if keep and "unknown_fields" in row:
            row["unknown_fields"] = [f for f in row["unknown_fields"] if f not in keep]
        items.append(_jsonable(row))
        links.append({"item_id": item_id, "url": d["_link"], "role": "latest", "checked_at": now})
        if "_extracted" in filled.get(item_id, {}).get("model", ()):
            kept_details.add(item_id)          # 모델이 근거와 함께 쓴 상세 내용을 둔다
        else:
            details.extend({"item_id": item_id, **line} for line in d["_details"])
        text, digest = _raw_hash(d["_raw"])
        raws.append({"source_id": source_id, "url": d["_link"], "external_id": d["external_id"],
                     "title": d["title"], "body_text": text, "body_hash": digest,
                     "kind": d.get("_raw_kind", "api_record")})

    # 열 구성이 같은 행끼리 묶어 보낸다. 섞어 보내면 빠진 열이 빈 값으로 덮인다.
    groups: dict[frozenset, list[dict]] = {}
    for r in items:
        groups.setdefault(frozenset(r), []).append(r)
    for rows in groups.values():
        db.upsert("item", rows, "id")
    db.upsert("item_link", links, "item_id,url")

    # 상세 내용은 항목 단위로 갈아 끼운다 (줄 수가 줄어든 경우를 위해).
    ids = [r["id"] for r in items if r["id"] in set(old_ids) and r["id"] not in kept_details]
    for part in db.chunks(ids, 100):
        db.client().table("detail_line").delete().in_("item_id", part).execute()
    db.upsert("detail_line", details, "item_id,ord")

    seen = set()
    unique_raws = [r for r in raws if (key := (r["url"], r["body_hash"])) not in seen
                   and not seen.add(key)]
    db.upsert("raw_document", unique_raws, "url,body_hash", ignore_duplicates=True)

    db.client().table("source").update(
        {"last_success_at": now, "last_checked_at": now}).eq("id", source_id).execute()

    return {"source": source_id, "drafts": len(drafts), "new": new_count,
            "updated": len(items) - new_count, "kept": kept, "places": len(places)}


def sync_dates(source_id: str, listed: dict[str, tuple]) -> int:
    """목록에서 본 기간이 DB 와 다르면 고친다. 상세를 다시 부르지 않는 출처가 변경을 따라가는 방법이다.

    listed: 고유 번호 → (시작일, 종료일). 바꾼 기록은 status_log 에 이전 값과 함께 남긴다.
    """
    if not listed:
        return 0
    table, moved = db.client().table, 0
    now = config.now_kst().isoformat(timespec="seconds")
    for old in db.select_all("item", "id,external_id,start_date,end_date,state", source_id=source_id):
        new = listed.get(old["external_id"])
        if not new or not new[0] or not new[1] or old["state"] in ("hidden", "cancelled"):
            continue
        start, end = new[0].isoformat(), new[1].isoformat()
        if (start, end) == (old["start_date"], old["end_date"]):
            continue
        table("item").update({"start_date": start, "end_date": end, "state": "changed",
                              "last_verified_at": now, "updated_at": now}).eq("id", old["id"]).execute()
        table("status_log").insert({"target_type": "item", "target_id": old["id"], "from_state": old["state"],
                                    "to_state": "changed", "basis": "공공 API 목록의 기간이 바뀜", "decided_by": "rule",
                                    "old_values": {"start_date": old["start_date"], "end_date": old["end_date"]}}).execute()
        moved += 1
    return moved


def protected(row: dict, filled: dict[str, set]) -> set[str]:
    """이번 수집 값으로 덮어쓰면 안 되는 칸.

    사람이 넣은 칸은 언제나 둔다. 모델이 채운 칸은 수집기가 그 칸을 읽지 못했을 때만 둔다.
    """
    human = {f for f in filled.get("human", ()) if not f.startswith("_")}
    model = {f for f in filled.get("model", ()) if not f.startswith("_") and row.get(f) is None}
    return human | model


def _raw_hash(row: dict) -> tuple[str, str]:
    from collector.sources._normalize import body_hash
    return body_hash(row)


def expire(today: date | None = None) -> int:
    """종료일이 지난 항목을 만료로 바꾼다. 삭제하지 않는다."""
    today = today or config.today_kst()
    now = config.now_kst().isoformat(timespec="seconds")
    changed: list[dict] = []
    for column in ("end_date", "apply_end"):
        q = (db.client().table("item").update({"state": "expired", "updated_at": now})
             .in_("state", ["active", "changed"]).lt(column, today.isoformat()))
        if column == "apply_end":
            q = q.eq("category", "benefit")
        changed.extend(q.execute().data)
    logs = [{"target_type": "item", "target_id": r["id"], "from_state": "active",
             "to_state": "expired", "basis": "종료일 경과", "decided_by": "rule"} for r in changed]
    for part in db.chunks(logs):
        db.client().table("status_log").insert(part, returning="minimal").execute()
    return len(changed)
