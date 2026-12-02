"""사람이 입력한 값의 검사와 저장 (운영 화면이 쓴다).

사람이 원문을 보고 넣은 값은 근거 방법 'human' 으로 남긴다.
다시 수집해도 사람이 넣은 값은 덮어쓰지 않는다 (store.save_drafts 가 지킨다).
"""

from __future__ import annotations

import hashlib
import re
import uuid
from datetime import date

from collector.common import config, db
from collector.pipeline.extract import personal

TEXT_COLS = ("time_text", "place_text", "organizer", "target_text", "cost_text",
             "apply_method", "contact")
DATE_COLS = ("start_date", "end_date", "apply_start", "apply_end")
CATEGORIES = {"public_event": "공공 행사", "benefit": "혜택",
              "private_public_space": "민간 행사(공공 공간)",
              "private_private_space": "민간 행사(사유 공간)"}
DATE_NAMES = {"start_date": "시작일", "end_date": "종료일", "apply_start": "신청 시작일",
              "apply_end": "신청 마감일"}
REVIEWER = "operator"
_MOBILE = re.compile(r"01[016789][-.\s]?\d{3,4}[-.\s]?\d{4}")
# 서울 바깥의 좌표는 잘못 넣은 것으로 본다.
LAT_RANGE, LNG_RANGE = (37.41, 37.72), (126.76, 127.19)


def clean_form(form: dict[str, str], *, new: bool) -> tuple[dict, list[str]]:
    """화면에서 온 글자들을 (저장할 값, 오류 문구)로 바꾼다. 빈 칸은 값에 넣지 않는다."""
    values, errors = {}, []
    names = TEXT_COLS + DATE_COLS + (("title",) if new else ())
    for name in names:
        text = " ".join((form.get(name) or "").split())
        if not text:
            continue
        if name in DATE_COLS:
            try:
                date.fromisoformat(text)
            except ValueError:
                errors.append(f"{DATE_NAMES[name]}: 날짜는 2026-12-05 처럼 적습니다")
                continue
        values[name] = text
    if personal(values.get("contact", "")):
        errors.append("문의처에 휴대전화 번호와 이메일은 넣지 않습니다 (기관·부서 전화만)")
    start, end = values.get("start_date"), values.get("end_date")
    if start and end and start > end:
        errors.append("시작일이 종료일보다 늦습니다")
    a, b = values.get("apply_start"), values.get("apply_end")
    if a and b and a > b:
        errors.append("신청 시작일이 신청 마감일보다 늦습니다")
    if new:
        if "title" not in values:
            errors.append("명칭을 적어 주세요 (원문 그대로)")
        if "start_date" not in values and form.get("category") != "benefit":
            errors.append("시작일을 적어 주세요")
        url = (form.get("url") or "").strip()
        if not re.match(r"https?://\S+$", url):
            errors.append("원문 주소는 http 로 시작하는 주소 하나를 적습니다")
        if form.get("category") not in CATEGORIES:
            errors.append("분류를 골라 주세요")
    return values, errors


def unknown_of(item: dict) -> list[str]:
    return [f for f in TEXT_COLS if not item.get(f)]


def _evidence(item_id: str, values: dict) -> None:
    table = db.client().table
    table("field_evidence").delete().eq("item_id", item_id).eq("method", "human") \
        .in_("field", list(values)).execute()
    table("field_evidence").insert([
        {"item_id": item_id, "field": f, "value": v, "method": "human", "reviewer": REVIEWER}
        for f, v in values.items()]).execute()


def update_item(item: dict, values: dict, place_id: str | None = None) -> list[str]:
    """기존 항목에 사람이 넣은 값을 반영한다. 바뀐 칸의 이름을 돌려준다."""
    changed = {k: v for k, v in values.items() if str(item.get(k) or "") != v}
    if place_id and place_id != item.get("place_id"):
        changed["place_id"] = place_id
    if not changed:
        return []
    merged = {**item, **changed}
    patch = {**changed, "unknown_fields": unknown_of(merged),
             "manual_checked_on": config.today_kst().isoformat(),
             "updated_at": config.now_kst().isoformat(timespec="seconds")}
    db.client().table("item").update(patch).eq("id", item["id"]).execute()
    _evidence(item["id"], changed)
    return list(changed)


def create_item(source: dict, url: str, category: str, values: dict,
                place_id: str | None = None) -> tuple[str, bool]:
    """사람이 점검하는 채널에서 찾은 글을 항목으로 넣는다. (항목 id, 새로 만들었는지)

    같은 채널의 같은 주소를 다시 넣으면 새로 만들지 않고 고친다.
    감시 목록의 공식 채널에서 온 글이므로 확인 수준은 '공지확인'이다 (규칙).
    """
    table = db.client().table
    external_id = "manual:" + hashlib.sha1(url.encode()).hexdigest()[:16]
    old = table("item").select("*").eq("source_id", source["id"]) \
        .eq("external_id", external_id).execute().data
    now = config.now_kst().isoformat(timespec="seconds")
    if old:
        update_item(old[0], values, place_id)
        return old[0]["id"], False
    item_id = str(uuid.uuid4())
    row = {"id": item_id, "region_id": source["region_id"], "source_id": source["id"],
           "external_id": external_id, "category": category, "verify_level": "confirmed",
           "state": "active", "place_id": place_id, **values}
    row.setdefault("organizer", source["org"])
    row["unknown_fields"] = unknown_of(row)
    row["manual_checked_on"] = config.today_kst().isoformat()
    table("item").insert(row).execute()
    table("item_link").insert({"item_id": item_id, "url": url, "role": "latest",
                               "checked_at": now}).execute()
    _evidence(item_id, values)
    table("source").update({"last_checked_at": now}).eq("id", source["id"]).execute()
    return item_id, True


def clean_place(form: dict[str, str]) -> tuple[dict, list[str]]:
    name = " ".join((form.get("name") or "").split())
    errors = [] if name else ["장소 이름을 적어 주세요"]
    try:
        lat, lng = float(form.get("lat") or ""), float(form.get("lng") or "")
        if not (LAT_RANGE[0] <= lat <= LAT_RANGE[1] and LNG_RANGE[0] <= lng <= LNG_RANGE[1]):
            errors.append("좌표가 서울 범위를 벗어납니다 (위도 37.4~37.7, 경도 126.8~127.2)")
    except ValueError:
        lat = lng = 0.0
        errors.append("위도와 경도는 37.5759 처럼 숫자로 적습니다")
    place = {"id": "op-" + hashlib.sha1(name.encode()).hexdigest()[:10], "region_id": "seoul-jongno",
             "name": name, "address": " ".join((form.get("address") or "").split()) or None,
             "lat": lat, "lng": lng, "coord_source": "operator"}
    return place, errors


def make_tasks(source_id: str, needed=("target_text", "cost_text", "apply_method")) -> int:
    """자동 수집으로 채우지 못한 칸이 있는 진행·예정 항목마다 사람 확인 과제를 만든다."""
    table = db.client().table
    have = {t["target_id"] for t in db.select_all("review_task", "target_id", kind="manual_check")}
    rows = []
    for i in db.select_all("item", "*", source_id=source_id):
        if i["state"] not in ("active", "changed") or i["id"] in have:
            continue
        missing = [f for f in needed if not i.get(f)]
        if missing:
            rows.append({"kind": "manual_check", "target_type": "item", "target_id": i["id"],
                         "title": f"값 입력: {i['title']}"[:200],
                         "due_on": i.get("apply_end") or i.get("start_date"),
                         "result": {"missing": missing}})
    if rows:
        table("review_task").insert(rows).execute()
    return len(rows)


def host_source(host: str, org: str) -> dict:
    """자주 나오는 누리집을 감시 목록의 공식 채널로 넣을 행. 사람이 확인한 뒤에만 넣는다."""
    return {"id": "host-" + re.sub(r"[^a-z0-9]+", "-", host.lower()).strip("-"),
            "region_id": config.REGION_ID, "group_name": "탐색에서 찾은 공식 채널", "org": org,
            "name": host, "url": f"https://{host}/", "url_checked": True, "paths": ["manual"],
            "path_now": "manual", "run_env": "pc", "added_by": "repeat_source",
            "official_basis": f"운영자가 확인함 ({config.today_kst().isoformat()})"}


def register_host(host: str, org: str) -> None:
    db.client().table("source").upsert(host_source(host, org), on_conflict="id").execute()


SPOT_TYPES = ("광장", "공원", "상권", "시장", "문화시설", "기타")


def spot_from_request(req: dict, kind: str) -> dict:
    """이용자가 제안한 장소로 만들 spot. 주 1회 탐색(등급 하)으로 시작한다."""
    name = " ".join(req["name"].split())
    digest = hashlib.sha1(f"{req['region_id']}|{name}".encode()).hexdigest()[:10]
    return {"id": f"u-{digest}", "region_id": req["region_id"], "name": name, "aliases": [],
            "type": kind if kind in SPOT_TYPES else "기타", "grade": "하", "status": "active"}


def approve_spot_request(req: dict, kind: str) -> str:
    """제안을 받아들인다: spot 을 만들고, 제안한 사람의 관심 장소에 넣는다. 누가 제안했는지는 화면에 내지 않는다."""
    table = db.client().table
    spot = spot_from_request(req, kind)
    table("spot").upsert(spot, on_conflict="id").execute()
    table("user_spot").upsert({"user_id": req["user_id"], "spot_id": spot["id"]},
                              on_conflict="user_id,spot_id").execute()
    table("spot_request").update({"status": "approved", "spot_id": spot["id"]}).eq("id", req["id"]).execute()
    return spot["id"]


def reject_spot_request(req: dict, reply: str) -> None:
    db.client().table("spot_request").update({
        "status": "rejected", "reply": " ".join(reply.split())[:200] or "공개 장소로 확인되지 않았습니다"}) \
        .eq("id", req["id"]).execute()


def close_task(task: dict, status: str, minutes: int | None, note: dict) -> None:
    db.client().table("review_task").update({
        "status": status, "minutes": minutes, "result": {**(task.get("result") or {}), **note},
        "done_at": config.now_kst().isoformat(timespec="seconds")}).eq("id", task["id"]).execute()
