"""정답 문서와 언급 묶음 정답으로 채점한다 (무료, DB 만 읽음).

    python -m collector.jobs.score_golden

정답은 data/golden/ 에 있다. 사람이 확정한 것(confirmed: true)만 센다.
정답 문서: 일시·신청 기간 네 칸이 정답과 같은지. 언급 묶음: 같은 행사로 묶였는지, 독립 출처 수와 판정이 같은지.
"""

from __future__ import annotations

import sys

import yaml

from collector.common import config, db
from collector.pipeline import candidates as cd

GOLDEN = config.ROOT / "data" / "golden"
DATE_FIELDS = ("start_date", "end_date", "apply_start", "apply_end")


def score_document(answer: dict, item: dict | None) -> tuple[int, list[str]]:
    """(맞은 칸 수, 틀린 칸의 설명)"""
    wrong = [f"{f}: 정답 {answer.get(f)} / 저장된 값 {(item or {}).get(f)}"
             for f in DATE_FIELDS if (item or {}).get(f) != answer.get(f)]
    return len(DATE_FIELDS) - len(wrong), wrong


def score_group(group: dict, mentions: list[dict], cands: dict[str, dict]) -> list[str]:
    """틀린 점의 설명. 비어 있으면 정답과 같다."""
    rows = [m for m in mentions if m["url"] in set(group["urls"]) and m["candidate_id"] in cands]
    ids = {m["candidate_id"] for m in rows}
    if len(ids) != 1:
        return [f"같은 행사로 묶이지 않음 (후보 {len(ids)}개)"]
    cand, answer = cands[ids.pop()], group["answer"]
    count = len(set(cd.cluster_keys(rows).values()))
    out = []
    if count != answer["independent_count"]:
        out.append(f"독립 출처: 정답 {answer['independent_count']} / 계산 {count}")
    if cand["status"] != answer["status"]:
        out.append(f"판정: 정답 {answer['status']} / 현재 {cand['status']}")
    return out


def main() -> int:
    config.load_env()
    docs = yaml.safe_load((GOLDEN / "notices.yaml").read_text(encoding="utf-8"))["documents"]
    groups = yaml.safe_load((GOLDEN / "mention_groups.yaml").read_text(encoding="utf-8"))["groups"]
    items = {f"library-{i['external_id']}": i for i in db.select_all("item", "*", source_id="jongno-library")}
    sure = [d for d in docs if d.get("confirmed")]
    right = 0
    for d in sure:
        got, wrong = score_document(d["answer"], items.get(d["id"]))
        right += got
        for w in wrong:
            print(f"  × {d['id']} {w}")
    total = len(sure) * len(DATE_FIELDS)
    print(f"정답 문서: 확정 {len(sure)}/{len(docs)}건. "
          + (f"일시·신청 기간 {right}/{total}칸 일치 (정확도 {right / total:.0%})" if total else "확정된 문서가 없어 채점하지 않음"))

    cands = {c["id"]: c for c in db.select_all("candidate", "*") if not cd.merged_into(c)}
    mentions = [m for m in db.select_all("mention", "*") if m["candidate_id"]]
    sure = [g for g in groups if g.get("confirmed")]
    ok = 0
    for g in sure:
        wrong = score_group(g, mentions, cands)
        ok += not wrong
        for w in wrong:
            print(f"  × {g['id']} {g['event']}: {w}")
    print(f"언급 묶음: 확정 {len(sure)}/{len(groups)}개. " + (f"{ok}/{len(sure)}개 일치" if sure else "확정된 묶음이 없어 채점하지 않음"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
