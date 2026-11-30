"""게시판 글의 LLM 추출 (유료 호출). 본인 PC 에서 돌린다.

    python -m collector.jobs.extract_notices --dry-run   부를 글 수만 센다 (호출 없음)
    python -m collector.jobs.extract_notices --limit 3   3건만 추출
    python -m collector.jobs.extract_notices             아직 추출하지 않은 글 전부
    python -m collector.jobs.extract_notices --force     이미 추출한 글도 다시

글 1건에 경량 모델 1회. 검사에서 걸린 글만 상위 모델로 1회 더 부른다.
날짜·장소처럼 게시판의 정해진 칸에서 규칙으로 읽은 값은 모델의 답으로 덮어쓰지 않는다.
모델은 본문에만 있는 대상·참가비·신청 방법·문의처와 상세 내용을 채운다.
"""

from __future__ import annotations

import argparse
import json
import sys

from collector.common import config, db, llm
from collector.pipeline.extract import Checked, check_reply

SOURCE_ID = "jongno-library"
KIND = "extract-notice"
# 모델이 채우는 칸: 추출 필드 → item 열
FILLS = {"target": "target_text", "cost": "cost_text", "apply_method": "apply_method",
         "contact": "contact"}
MARK = "_extracted"
CHECK_UNKNOWN = ("time_text", "place_text", "organizer", "target_text", "cost_text",
                 "apply_method", "contact")


def material_of(raw: dict) -> tuple[str, str]:
    """(제목, 자료 글). 자료는 게시판의 정해진 칸과 본문이다."""
    data = json.loads(raw["body_text"])
    title = data.get("subject") or raw["title"]
    # 제목도 자료에 넣는다. 근거 구절은 자료 안에서만 찾기 때문이다.
    lines = [f"제목: {title}"] + [f"{k}: {v}" for k, v in (data.get("fields") or {}).items() if v]
    return title, "\n".join(lines) + "\n\n" + (data.get("body") or "")


def run_model(tier: str, system: str, user: str, material: str) -> tuple[list[Checked], list[str], float]:
    """한 단계(경량 또는 상위)의 추출. 양식이 깨지면 같은 단계에서 1회 다시 부른다."""
    cost = 0.0
    for _ in range(2):
        reply = llm.call(KIND, tier, system, user)
        cost += reply.usd
        data = llm.parse_json(reply.text)
        if data is not None:
            break
    items, problems = check_reply(data, material)
    return items, problems, cost


def problems_of(items: list[Checked], reply_problems: list[str], item: dict) -> list[str]:
    out = list(reply_problems)
    if len(items) > 1:
        out.append(f"한 글에 행사가 {len(items)}개 들어 있음")
    for c in items:
        out += c.problems
        start = c.values.get("start_date")
        if start and start != item["start_date"]:
            out.append(f"본문의 시작일 {start} 이 게시판 칸의 {item['start_date']} 과 다름")
    return out


def apply(item: dict, raw_id: str, c: Checked) -> list[str]:
    """근거가 확인된 값으로 빈 칸만 채운다. 채운 칸의 이름을 돌려준다."""
    patch, evidence = {}, []
    for field, column in FILLS.items():
        if field in c.values and not item.get(column):
            patch[column] = c.values[field]
            evidence.append({"item_id": item["id"], "field": column, "value": c.values[field],
                             "raw_document_id": raw_id, "quote": c.quotes[field], "method": "model"})
    table = db.client().table
    table("field_evidence").delete().eq("item_id", item["id"]).eq("method", "model").execute()
    # 채운 값이 없어도 '추출을 마쳤다'는 표시를 남긴다. 같은 글을 다시 부르지 않기 위해서다.
    table("field_evidence").insert({"item_id": item["id"], "field": MARK, "raw_document_id": raw_id,
                                    "method": "model"}).execute()
    if evidence:
        merged = {**item, **patch}
        patch["unknown_fields"] = [f for f in CHECK_UNKNOWN if not merged.get(f)]
        patch["updated_at"] = config.now_kst().isoformat(timespec="seconds")
        table("item").update(patch).eq("id", item["id"]).execute()
        table("field_evidence").insert(evidence).execute()
    if c.details:
        table("detail_line").delete().eq("item_id", item["id"]).execute()
        table("detail_line").insert([{"item_id": item["id"], **d} for d in c.details]).execute()
    return [k for k in patch if k in FILLS.values()]


def review(kind: str, item: dict | None, title: str, result: dict) -> None:
    db.client().table("review_task").insert({
        "kind": kind, "target_type": "item" if item else None,
        "target_id": item["id"] if item else None, "title": title[:200], "result": result,
    }).execute()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    config.load_env()

    items = {i["external_id"]: i for i in db.select_all("item", "*", source_id=SOURCE_ID)
             if i["state"] in ("active", "changed")}
    raws = {}                                   # 글마다 가장 최근 원문 하나
    for r in sorted(db.select_all("raw_document", "*", source_id=SOURCE_ID),
                    key=lambda r: r["fetched_at"]):
        raws[r["external_id"]] = r
    done = {e["item_id"] for e in db.select_all("field_evidence", "item_id", method="model")}
    done |= {t["target_id"] for t in db.select_all("review_task", "target_id", kind="manual_check")}
    todo = [(items[k], raws[k]) for k in sorted(items, key=int)
            if k in raws and (args.force or items[k]["id"] not in done)]
    if args.limit:
        todo = todo[: args.limit]

    spent, cap = llm.spent_this_month(), llm.cap_usd()
    print(f"추출할 글 {len(todo)}건 (경량 {llm.model_name('light')}, 상위 {llm.model_name('strong')}). "
          f"이번 달 사용 ${spent:.4f} / 상한 ${cap:.2f}")
    if args.dry_run or not todo:
        return 0

    system, template = llm.load_prompt(KIND)
    total, filled, strong, sent = 0.0, 0, 0, 0
    for item, raw in todo:
        title, material = material_of(raw)
        user = llm.fill(template, {
            "기관명": item.get("organizer") or "종로구립도서관", "채널명": "종로구립도서관 독서·문화 프로그램",
            "제목": title, "게시일": "", "주소": raw["url"], "본문 텍스트": material,
            "첨부 파일명": "없음", "첨부에서 추출한 텍스트": "",
        })
        try:
            checked, reply_problems, cost = run_model("light", system, user, material)
            total += cost
            problems = problems_of(checked, reply_problems, item)
            if problems:                        # 걸린 글은 상위 모델로 1회 다시 본다
                strong += 1
                checked, reply_problems, cost = run_model("strong", system, user, material)
                total += cost
                problems = problems_of(checked, reply_problems, item)
        except llm.CapReached as e:
            review("cap_reached", None, str(e), {"left": len(todo)})
            print("중단:", e)
            return 1

        got = apply(item, raw["id"], checked[0]) if len(checked) == 1 else []
        filled += bool(got)
        if problems:
            sent += 1
            review("manual_check", item, f"추출 확인: {item['title']}", {"problems": problems})
        dropped = checked[0].dropped if len(checked) == 1 else []
        print(f"  {item['external_id']} {item['title'][:24]:<24} 채움 {got or '-'}"
              + (f" 버림 {dropped}" if dropped else "") + (f" 검수 {problems}" if problems else ""))

    print(f"끝. 값이 채워진 글 {filled}/{len(todo)}건, 상위 모델 재시도 {strong}건, "
          f"사람 확인으로 보낸 글 {sent}건, 이번 실행 추정 비용 ${total:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
