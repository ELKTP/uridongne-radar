"""감시 목록 공식 채널의 글을 자동으로 읽어 '공지확인' 항목으로 넣는다 (본인 PC 의 read_deferred 가 쓴다).

공지확인은 가장 믿는 등급이므로 조금이라도 걸리면 넣지 않고 사람 확인에 남긴다:
글 하나에 행사 하나, 명칭·시작일·장소의 근거 구절이 원문에 글자 그대로 있음, 날짜 검사 통과,
아직 끝나지 않음, 탐색한 장소(또는 종로)의 행사임. 본문 글만 읽으므로 포스터 이미지·첨부에만 있는 값은 채우지 못한다.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from datetime import date

from collector.common import config, db
from collector.pipeline import candidates as cd
from collector.pipeline import manual
from collector.pipeline.extract import Checked, check_reply, squash

COLUMNS = {"title": "title", "start_date": "start_date", "end_date": "end_date", "time_text": "time_text",
           "place_text": "place_text", "organizer": "organizer", "target": "target_text",
           "cost": "cost_text", "apply_start": "apply_start", "apply_end": "apply_end",
           "apply_method": "apply_method", "contact": "contact"}
REGION_WORDS = ("종로",)
# 집회·시위는 싣지 않는다. 이런 말이 명칭이나 상세 내용에 있으면 자동으로 넣지 않고 사람 확인에 남긴다.
_RALLY = re.compile(r"집회|시위|규탄|궐기|결의대회|총파업|농성|행진 ?투쟁|투쟁")


def accept(data: dict | None, text: str, words: list[str], today: date) -> tuple[Checked | None, str, list[str]]:
    """(넣어도 되는 항목, 분류, 넣지 못하는 이유들). 이유가 있으면 항목은 None 이다."""
    items, problems = check_reply(data, text)
    if problems:
        return None, "", problems
    if len(items) != 1:
        return None, "", [f"한 글에 행사가 {len(items)}개 들어 있음 (목록 화면일 수 있음)"]
    c, v = items[0], items[0].values
    problems = list(c.problems)
    if "place_text" not in v:
        problems.append("장소의 근거를 확인하지 못함")
    if _RALLY.search(v.get("title", "") + " ".join(d["sentence"] for d in c.details)):
        problems.append("집회 성격으로 보임 (사람 확인)")
    last = v.get("end_date") or v.get("start_date")
    if last and last < today.isoformat():
        problems.append("이미 끝난 행사")
    where = squash(v.get("title", "") + v.get("place_text", "") + v.get("region_text", ""))
    if not any(squash(w) in where for w in [*words, *REGION_WORDS]):
        problems.append("탐색한 장소나 종로의 행사인지 확인되지 않음")
    raw = (data or {}).get("items") or [{}]
    category = raw[0].get("category") if isinstance(raw[0], dict) else None
    return (None if problems else c), category if category in manual.CATEGORIES else "public_event", problems


def at_words(values: dict, words: list[str]) -> bool:
    """행사의 이름·장소·지역 표기에 이 낱말들(spot 의 이름과 별칭) 가운데 하나가 글자 그대로 있는가."""
    where = squash(values.get("title", "") + values.get("place_text", "") + values.get("region_text", ""))
    return any(squash(w) in where for w in words)


def same_item(values: dict, items: list[dict]) -> dict | None:
    """이미 있는 항목 가운데 같은 행사 (이름이 같고 기간이 겹침)."""
    for i in items:
        if cd.same_name(i["title"], values["title"]) and \
                cd.overlaps(values["start_date"], values.get("end_date"), i["start_date"], i["end_date"]):
            return i
    return None


def save(source: dict, url: str, category: str, c: Checked, spot: dict, places: list[dict],
         region_id: str | None = None) -> str:
    """근거가 확인된 값으로 '공지확인' 항목을 만든다. 같은 주소를 다시 넣지 않는다. 항목 id 를 돌려준다.
    region_id 를 주지 않으면 채널의 지역으로 넣는다. places 는 그 지역의 장소만 넘긴다."""
    table = db.client().table
    external_id = "auto:" + hashlib.sha1(url.encode()).hexdigest()[:16]
    old = table("item").select("id").eq("source_id", source["id"]).eq("external_id", external_id).execute().data
    if old:
        return old[0]["id"]
    values = {col: c.values[f] for f, col in COLUMNS.items() if f in c.values}
    place = next((p for p in places if p["name"] == values["place_text"]), None) or \
        next((p for p in places if p["name"] == spot["name"] and squash(spot["name"]) in squash(values["place_text"])), None)
    item_id = str(uuid.uuid4())
    row = {"id": item_id, "region_id": region_id or source["region_id"], "source_id": source["id"],
           "external_id": external_id, "category": category, "verify_level": "confirmed",
           "state": "active", "place_id": place["id"] if place else None, "spot_id": spot["id"], **values}
    row.setdefault("organizer", source["org"])
    row["unknown_fields"] = manual.unknown_of(row)
    now = config.now_kst().isoformat(timespec="seconds")
    table("item").insert(row).execute()
    table("item_link").insert({"item_id": item_id, "url": url, "role": "latest", "checked_at": now}).execute()
    table("field_evidence").insert([
        {"item_id": item_id, "field": col, "value": c.values[f], "quote": c.quotes[f], "method": "model"}
        for f, col in COLUMNS.items() if f in c.values]).execute()
    if c.details:
        table("detail_line").insert([{"item_id": item_id, **d} for d in c.details]).execute()
    table("source").update({"last_success_at": now}).eq("id", source["id"]).execute()
    return item_id


def repeat_hosts(pairs: list[tuple[str, str, str]], skip, at_least: int = 3) -> list[tuple[str, str, list[str]]]:
    """같은 spot 의 정보를 여러 번 준 누리집 (docs/04 11장). pairs 는 (호스트, spot id, 주소).

    (호스트, spot id, 주소들)을 돌려준다. skip(host) 가 참인 호스트는 뺀다.
    """
    seen: dict[tuple[str, str], set[str]] = {}
    for host, spot_id, url in pairs:
        if host and spot_id and not skip(host):
            seen.setdefault((host, spot_id), set()).add(url)
    best: dict[str, tuple[str, list[str]]] = {}
    for (host, spot_id), urls in seen.items():
        if len(urls) >= at_least and len(urls) > len(best.get(host, ("", []))[1]):
            best[host] = (spot_id, sorted(urls))
    return [(host, spot_id, urls) for host, (spot_id, urls) in sorted(best.items())]
