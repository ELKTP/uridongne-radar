"""운영 화면: 사람 확인 과제의 입력 1쪽. 본인 PC 에서만 돈다.

    python -m collector.jobs.review_app          http://127.0.0.1:8765 를 연다
    python -m collector.jobs.review_app --port 9000

비밀 키로 DB 에 쓰기 때문에 배포된 웹에 두지 않고 내 PC 안에서만 연다(127.0.0.1).
다른 누리집이 이 화면에 몰래 값을 보내지 못하게, 실행할 때마다 새 확인값을 양식에 넣는다.
"""

from __future__ import annotations

import argparse
import html
import secrets
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from collector.common import config, db
from collector.pipeline import candidates as cd
from collector.pipeline import manual
from collector.pipeline import mentions as mt

CRAWL_SOURCES = ("jongno-library",)
TOKEN = secrets.token_urlsafe(24)
MENTION_CHANNEL = "manual_read"       # 사람이 원문을 읽고 넣은 언급
ORIGINS = {"official": "주최 측·기관의 공지 (공지확인 항목으로 실림)",
           "press": "언론 보도 (언급 1건으로 셈. 판정 기준을 채우면 '공지 확인불가'로 실림)",
           "other": "블로그·그 밖의 글 (언급 1건으로 셈)"}
TOGGLE = """<script>
const o=document.querySelector("[name=origin]");
function show(){document.querySelectorAll("[data-for]").forEach(x=>{
  x.style.display=(x.dataset.for=="official")==(o.value=="official")?"":"none"})}
o.addEventListener("change",show);show();
</script>"""
LABELS = {"title": "명칭 (원문 그대로)", "start_date": "시작일", "end_date": "종료일",
          "time_text": "시간 (원문 표기)", "place_text": "장소 (원문 표기)", "organizer": "주최",
          "target_text": "대상 (원문 그대로)", "cost_text": "참가비", "apply_start": "신청 시작일",
          "apply_end": "신청 마감일", "apply_method": "신청 방법",
          "contact": "문의처 (기관·부서 전화만)"}
STYLE = """
body{font-family:'Malgun Gothic',sans-serif;max-width:760px;margin:24px auto;padding:0 16px;color:#1c1c1c;line-height:1.5}
a{color:#0b57d0} nav a{margin-right:14px} h1{font-size:20px} h2{font-size:16px;margin-top:28px}
table{border-collapse:collapse;width:100%} td,th{border-bottom:1px solid #ddd;padding:7px 6px;text-align:left;font-size:14px}
label{display:block;margin-top:12px;font-size:13px;font-weight:bold}
input,select,textarea{width:100%;box-sizing:border-box;padding:7px;font-size:14px;font-family:inherit}
button{margin-top:16px;padding:9px 18px;font-size:14px;cursor:pointer}
.err{background:#fde8e8;border:1px solid #d33;padding:10px;margin:12px 0}
.ok{background:#e7f5e9;border:1px solid #2a8a3a;padding:10px;margin:12px 0}
.muted{color:#666;font-size:13px} .box{background:#f5f5f5;padding:10px;font-size:14px}
"""


def e(value) -> str:
    return html.escape(str(value if value is not None else ""))


def page(title: str, body: str) -> str:
    return (f"<!doctype html><html lang='ko'><meta charset='utf-8'><title>{e(title)}</title>"
            f"<style>{STYLE}</style><nav><a href='/'>과제 목록</a><a href='/new'>새 항목 입력</a>"
            f"<a href='/place'>장소 추가</a><a href='/spots'>장소 제안</a></nav><h1>{e(title)}</h1>{body}</html>")


def field(name: str, value="", kind="text", note="") -> str:
    hint = f" <span class='muted'>{e(note)}</span>" if note else ""
    return (f"<label>{e(LABELS.get(name, name))}{hint}"
            f"<input name='{name}' type='{kind}' value='{e(value)}'></label>")


def fields(values: dict, names) -> str:
    return "".join(field(n, values.get(n) or "", "date" if n in manual.DATE_COLS else "text")
                   for n in names)


def place_field(places: list[dict], current: str = "") -> str:
    options = "".join(f"<option value='{e(p['name'])}'>" for p in places)
    return ("<label>지도 위치 <span class='muted'>장소 사전의 이름을 골라야 지도에 표시됩니다. "
            "온라인 행사는 비워 둡니다</span>"
            f"<input name='place_name' list='places' value='{e(current)}'></label>"
            f"<datalist id='places'>{options}</datalist>")


def messages(errors: list[str]) -> str:
    return "".join(f"<div class='err'>{e(x)}</div>" for x in errors)


def hidden() -> str:
    return f"<input type='hidden' name='token' value='{TOKEN}'>"


def places() -> list[dict]:
    return sorted(db.select_all("place", "id,name", region_id="seoul-jongno"),
                  key=lambda p: p["name"])


def find_place(name: str) -> tuple[str | None, list[str]]:
    name = " ".join(name.split())
    if not name:
        return None, []
    hit = [p for p in places() if p["name"] == name]
    return (hit[0]["id"], []) if hit else (None, [f"장소 사전에 '{name}' 이 없습니다. 먼저 '장소 추가'에서 넣어 주세요"])


def one(table: str, row_id: str) -> dict | None:
    rows = db.client().table(table).select("*").eq("id", row_id).execute().data
    return rows[0] if rows else None


# ---- 화면 ----

def list_page(note: str = "") -> str:
    tasks = db.select_all("review_task", "*", status="open")
    waiting = [t for t in tasks if auto_only(t)]       # PC 작업이 자동으로 읽을 주소뿐인 과제는 사람 일이 아니다
    tasks = [t for t in tasks if not auto_only(t)]
    tasks.sort(key=lambda t: (t["due_on"] or "9999", t["created_at"]))
    rows = "".join(
        f"<tr><td>{e(t['due_on'] or '-')}</td><td><a href='/task?id={e(t['id'])}'>{e(t['title'])}</a></td>"
        f"<td>{e(', '.join(manual_label(f) for f in (t.get('result') or {}).get('missing', [])) or t['kind'])}</td></tr>"
        for t in tasks)
    done = len(db.select_all("review_task", "id", status="done"))
    body = (f"<div class='ok'>{e(note)}</div>" if note else "") + (
        f"<p>열린 과제 {len(tasks)}건, 끝낸 과제 {done}건. 기한(신청 마감이나 시작일)이 가까운 순서입니다.</p>"
        + (f"<p class='muted'>이 밖에 PC 작업(매일 09:30)이 자동으로 읽을 기관·공식 누리집 주소가 "
           f"{sum(len(t['result']['urls']) for t in waiting)}건 있습니다. 직접 하실 일은 없습니다.</p>" if waiting else "")
        +
        f"<table><tr><th>기한</th><th>과제</th><th>빠진 칸</th></tr>{rows}</table>")
    return page("사람 확인 과제", body)


def auto_only(task: dict) -> bool:
    """이 과제의 주소가 모두 PC 작업(read_deferred)이 자동으로 읽을 것인가."""
    from collector.jobs import discover_web as dw
    urls = (task.get("result") or {}).get("urls") or []
    return bool(urls) and task.get("target_type") == "spot" and         all(u.get("reason") in (dw.DEFERRED, dw.OFFICIAL) for u in urls)


def manual_label(name: str) -> str:
    return LABELS.get(name, name).split(" (")[0]


def task_page(task: dict, errors=(), form: dict | None = None) -> str:
    item = one("item", task["target_id"]) if task.get("target_type") == "item" else None
    head = f"<p class='muted'>종류 {e(task['kind'])} · 기한 {e(task['due_on'] or '-')}</p>"
    problems = (task.get("result") or {}).get("problems")
    if problems:
        head += "<div class='box'>확인할 점: " + e(" / ".join(problems)) + "</div>"
    if not item:
        urls = (task.get("result") or {}).get("urls") or []
        if urls:
            head += ("<p class='muted'>자동으로 열어 볼 수 없던 검색 결과입니다. 직접 열어 보고, 이 장소의 "
                     "행사가 맞으면 '새 항목 입력'으로 넣습니다. 주최 측 공지면 '주최 측·기관의 공지'로, "
                     "기사나 블로그 글이면 '언론 보도'·'블로그·그 밖의 글'로 고릅니다.</p><table>" + "".join(
                         f"<tr><td><a href='{e(u.get('url'))}' target='_blank' rel='noreferrer'>"
                         f"{e(u.get('title') or u.get('url'))}</a><br><span class='muted'>"
                         f"{e(u.get('reason'))}</span></td></tr>" for u in urls) + "</table>")
        if task.get("kind") == "blocked_host":
            body = head + (
                "<p>이 누리집이 우리 수집기의 접속을 거부했습니다(차단 응답). 이 과제가 열려 있는 동안에는 자동으로 열지 않습니다.</p>"
                "<p class='muted'>그대로 두면 계속 열지 않습니다. 과제를 닫으면 다음 실행부터 다시 열어 봅니다. "
                "차단을 피해 가는 방법은 쓰지 않으니, 닫기 전에 그 누리집이 수집을 허용하는지 먼저 확인해 주세요.</p>"
                f"<form method='post' action='/task?id={e(task['id'])}'>{hidden()}"
                "<button name='do' value='skip'>차단을 풀고 닫기</button></form>")
            return page(task["title"], body)
        if task.get("target_type") == "host":
            body = head + messages(list(errors)) + (
                "<p class='muted'>이 누리집이 행사를 여는 기관·운영자의 공식 누리집이면 이름을 적고 등록합니다. "
                "등록하면 감시 목록에 들어가, 다음부터 이곳의 글은 본인 PC 에서만 열어 공지로 읽습니다. "
                "블로그·커뮤니티·소식 모음이면 '공식 채널 아님'을 누릅니다.</p>"
                f"<form method='post' action='/task?id={e(task['id'])}'>{hidden()}"
                "<label>기관·운영자 이름<input name='org'></label>"
                "<button name='do' value='register'>공식 채널로 등록</button> "
                "<button name='do' value='skip'>공식 채널 아님 (닫기)</button></form>")
            return page(task["title"], body)
        body = head + (f"<form method='post' action='/task?id={e(task['id'])}'>{hidden()}"
                       "<button name='do' value='skip'>확인함 (닫기)</button></form>")
        return page(task["title"], body)
    links = db.client().table("item_link").select("url").eq("item_id", item["id"]) \
        .eq("role", "latest").execute().data
    link = links[0]["url"] if links else ""
    place = one("place", item["place_id"]) if item.get("place_id") else None
    shown = {**item, **(form or {})}
    body = head + (
        f"<p><a href='{e(link)}' target='_blank' rel='noreferrer'>원문 열기 (새 창)</a></p>"
        f"<div class='box'>{e(item['title'])}<br>{e(item['start_date'])} ~ {e(item['end_date'])}</div>"
        "<p class='muted'>원문(포스터 포함)을 보고 빈 칸을 채웁니다. 원문에 없는 값은 비워 둡니다. "
        "지어내거나 요약하지 않습니다.</p>" + messages(list(errors)) +
        f"<form method='post' action='/task?id={e(task['id'])}'>{hidden()}"
        + fields(shown, manual.TEXT_COLS + ("apply_start", "apply_end"))
        + place_field(places(), (form or {}).get("place_name", place["name"] if place else ""))
        + "<label>걸린 시간(분)<input name='minutes' type='number' min='0' max='600'></label>"
        "<button name='do' value='save'>저장하고 과제 끝내기</button> "
        "<button name='do' value='skip'>원문에도 없음 (건너뜀)</button></form>")
    return page(task["title"], body)


def options(pairs, current: str) -> str:
    return "".join(f"<option value='{e(k)}'{' selected' if current == k else ''}>{e(v)}</option>"
                   for k, v in pairs)


def new_page(errors=(), form: dict | None = None, note: str = "") -> str:
    form = form or {}
    sources = [s for s in db.select_all("source", "id,org,name,path_now")
               if s["path_now"] in ("manual", "request")]
    sources.sort(key=lambda s: (s["org"], s["name"]))
    spots = sorted(db.select_all("spot", "id,name", status="active"), key=lambda s: s["name"])
    body = (f"<div class='ok'>{e(note)}</div>" if note else "") + (
        "<p class='muted'>직접 열어 본 글에서 찾은 행사·혜택을 넣습니다. 값은 원문에 적힌 그대로 넣고, "
        "원문에 없는 칸은 비워 둡니다. 먼저 그 글이 어떤 글인지 고릅니다.</p>" + messages(list(errors)) +
        f"<form method='post' action='/new'>{hidden()}"
        f"<label>출처 종류<select name='origin'>{options(ORIGINS.items(), form.get('origin', 'official'))}"
        "</select></label>"
        "<label data-for='official'>채널 (감시 목록)<select name='source_id'>"
        + options(((s["id"], f"{s['org']} — {s['name']}") for s in sources), form.get("source_id", ""))
        + "</select></label>"
        "<label data-for='mention'>어느 장소(spot)의 행사인가<select name='spot_id'>"
        + options(((s["id"], s["name"]) for s in spots), form.get("spot_id", "")) + "</select></label>"
        f"<label>원문 주소<input name='url' type='url' value='{e(form.get('url', ''))}'></label>"
        "<label data-for='official'>분류<select name='category'>"
        + options(manual.CATEGORIES.items(), form.get("category", "")) + "</select></label>"
        + fields(form, ("title", "start_date", "end_date", "place_text"))
        + "<div data-for='official'>"
        + fields(form, tuple(c for c in manual.TEXT_COLS if c != "place_text") + ("apply_start", "apply_end"))
        + place_field(places(), form.get("place_name", "")) + "</div>"
        "<p class='muted' data-for='mention'>언론 보도와 블로그 글은 명칭·날짜·장소만 받습니다. "
        "기사나 글의 본문은 저장하지 않습니다. 언론 보도인지는 언론사 목록(press_domains.txt)으로 가립니다.</p>"
        "<button>넣기</button></form>" + TOGGLE)
    return page("새 항목 입력", body)


def place_page(errors=(), form: dict | None = None, note: str = "") -> str:
    form = form or {}
    inputs = "".join(
        f"<label>{label}<input name='{name}' value='{e(form.get(name, ''))}'></label>"
        for name, label in (("name", "장소 이름"), ("address", "주소 (선택)"),
                            ("lat", "위도 (예: 37.5759)"), ("lng", "경도 (예: 126.9769)")))
    body = (f"<div class='ok'>{e(note)}</div>" if note else "") + (
        "<p class='muted'>좌표는 공공데이터(예: 주소기반산업지원서비스, 서울 열린데이터광장)나 운영 기관이 "
        "공개한 값만 넣습니다. 지도 서비스에서 주소를 검색해 얻은 좌표는 약관을 확인하기 전에는 넣지 않습니다.</p>"
        + messages(list(errors)) + f"<form method='post' action='/place'>{hidden()}{inputs}"
        "<button>장소 사전에 넣기</button></form>")
    return page("장소 추가", body)


def spots_page(note: str = "", errors=()) -> str:
    """이용자가 보낸 새 관심 장소 제안. 누가 보냈는지는 보이지 않는다."""
    try:
        rows = db.select_all("spot_request", "id,region_id,name,note,created_at", status="open")
    except Exception:
        return page("장소 제안", "<div class='err'>아직 쓸 수 없습니다. Supabase 의 SQL Editor 에서 "
                                 "supabase/migrations/0004_spot_request.sql 을 실행해 주세요.</div>")
    names = {r["id"]: r["name"] for r in db.select_all("region", "id,name")}
    rows.sort(key=lambda r: r["created_at"])
    types = options(((t, t) for t in manual.SPOT_TYPES), "문화시설")
    cards = "".join(
        f"<form method='post' action='/spots' class='box' style='margin-top:12px'>{hidden()}"
        f"<input type='hidden' name='id' value='{e(r['id'])}'>"
        f"<b>{e(r['name'])}</b> · {e(names.get(r['region_id'], r['region_id']))}"
        f"<br><span class='muted'>{e(r.get('note') or '한마디 없음')} · {e(r['created_at'][:10])}</span>"
        f"<label>유형<select name='type'>{types}</select></label>"
        "<label>받지 않는 까닭 (받지 않을 때만)<input name='reply'></label>"
        "<button name='do' value='approve'>받아들이기 (장소 추가)</button> "
        "<button name='do' value='reject'>받지 않기</button></form>" for r in rows)
    body = (f"<div class='ok'>{e(note)}</div>" if note else "") + messages(list(errors)) + (
        "<p class='muted'>광장·공원·시장·상권·문화시설처럼 누구나 갈 수 있는 곳만 받습니다. 개인의 집이나 사업장, "
        "실제로 있는지 확인되지 않는 곳은 받지 않습니다. 받아들이면 주 1회 탐색 대상이 되고, 다음 정기 탐색에서 처음 조사합니다.</p>"
        f"<p>확인을 기다리는 제안 {len(rows)}건</p>{cards}")
    return page("장소 제안", body)


def post_spots(form: dict) -> str:
    req = one("spot_request", form.get("id", ""))
    if not req or req["status"] != "open":
        return spots_page(errors=["이미 처리된 제안입니다"])
    if form.get("do") == "approve":
        manual.approve_spot_request(req, form.get("type", ""))
        return spots_page(note=f"장소를 추가했습니다: {req['name']}")
    manual.reject_spot_request(req, form.get("reply", ""))
    return spots_page(note=f"받지 않았습니다: {req['name']}")


# ---- 처리 ----

def post_task(task: dict, form: dict) -> tuple[str, str | None]:
    """(화면, 옮겨 갈 주소)"""
    if form.get("do") == "skip":
        manual.close_task(task, "skipped", None, {"note": "원문에도 값이 없음"})
        return "", "/?note=skipped"
    if form.get("do") == "register" and task.get("target_type") == "host":
        org = " ".join((form.get("org") or "").split())
        if not org:
            return task_page(task, ["기관·운영자 이름을 적어 주세요"]), None
        manual.register_host(task["target_id"], org)
        manual.close_task(task, "done", None, {"registered": org})
        return "", "/?note=registered"
    item = one("item", task["target_id"])
    values, errors = manual.clean_form(form, new=False)
    place_id, place_errors = find_place(form.get("place_name", ""))
    errors += place_errors
    if errors:
        return task_page(task, errors, form), None
    changed = manual.update_item(item, values, place_id)
    if not changed:
        return task_page(task, ["바뀐 칸이 없습니다. 넣을 값이 없으면 '건너뜀'을 누르세요"], form), None
    minutes = int(form["minutes"]) if (form.get("minutes") or "").isdigit() else None
    manual.close_task(task, "done", minutes, {"filled": changed})
    return "", "/?note=saved"


def post_mention(form: dict) -> str:
    """언론 보도·블로그 등에서 사람이 읽은 내용을 언급 1건으로 넣고 바로 판정한다."""
    from collector.jobs import discover_web, judge_candidates
    values, errors = manual.clean_form({**form, "category": "private_public_space"}, new=True)
    spot = one("spot", form.get("spot_id", ""))
    if not spot:
        errors.append("장소(spot)를 골라 주세요")
    if "place_text" not in values:
        errors.append("장소를 원문 표기대로 적어 주세요 (날짜나 장소가 없는 글은 언급으로 세지 않습니다)")
    last = values.get("end_date") or values.get("start_date")
    if last and last < config.today_kst().isoformat():
        errors.append("이미 끝난 행사는 언급으로 넣지 않습니다")
    if errors:
        return new_page(errors, form)
    url = mt.normalize_url(form["url"].strip())
    host = mt.host_of(url)
    if discover_web.in_hosts(host, discover_web.listed("blocked_domains.txt") + discover_web.listed("lead_domains.txt")):
        return new_page(["이 누리집의 글은 언급으로 세지 않습니다 (다른 서비스의 목록·SNS). "
                         "주최 측 공지를 찾아 '주최 측·기관의 공지'로 넣어 주세요"], form)
    press = mt.is_press(url, discover_web.press_domains())
    picked = {k: values[k] for k in ("title", "start_date", "end_date", "place_text") if k in values}
    cd.add_mention(spot, url, picked, cands=cd.open_candidates(), channel=MENTION_CHANNEL,
                   body_key=url, simhash=None, is_press=press, exclude_reason=None)
    lines: list[str] = []
    judge_candidates.run(say=lines.append)
    note = f"언급 1건으로 넣었습니다 ({'언론 보도' if press else '일반 글'}로 셈): {values['title']}."
    if form.get("origin") == "press" and not press:
        note += f" {host} 은(는) 언론사 목록에 없어 일반 글로 셌습니다. 언론사가 맞으면 알려 주세요."
    return new_page(note=note + (" 판정: " + " / ".join(x.strip() for x in lines) if lines
                                 else " 판정: 아직 기준(독립 출처 3건, 언론 포함 시 2건)에 못 미칩니다."))


def post_new(form: dict) -> str:
    if form.get("origin") in ("press", "other"):
        return post_mention(form)
    values, errors = manual.clean_form(form, new=True)
    source = one("source", form.get("source_id", ""))
    if not source:
        errors.append("채널을 골라 주세요")
    place_id, place_errors = find_place(form.get("place_name", ""))
    errors += place_errors
    if errors:
        return new_page(errors, form)
    item_id, created = manual.create_item(source, form["url"].strip(), form["category"], values, place_id)
    return new_page(note=f"{'새 항목으로 넣었습니다' if created else '같은 주소의 기존 항목을 고쳤습니다'}: "
                         f"{values['title']} ({item_id[:8]})")


def post_place(form: dict) -> str:
    place, errors = manual.clean_place(form)
    if not errors and any(p["name"] == place["name"] for p in places()):
        errors.append("같은 이름의 장소가 이미 있습니다")
    if errors:
        return place_page(errors, form)
    db.client().table("place").insert(place).execute()
    return place_page(note=f"장소 사전에 넣었습니다: {place['name']}")


NOTES = {"saved": "저장했습니다. 항목에 반영됐습니다.", "skipped": "건너뜀으로 닫았습니다.",
         "registered": "감시 목록에 공식 채널로 등록했습니다."}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:      # 주소에 값이 실릴 수 있어 요청 기록을 찍지 않는다
        pass

    def _send(self, body: str, status: int = 200, location: str | None = None) -> None:
        data = body.encode("utf-8")
        self.send_response(303 if location else status)
        if location:
            self.send_header("Location", location)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _local(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _route(self, form: dict | None) -> None:
        url = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        if not self._local():
            return self._send("이 화면은 내 PC 에서만 엽니다.", 403)
        if form is not None and not secrets.compare_digest(form.get("token", ""), TOKEN):
            return self._send(page("다시 열어 주세요", "<p>화면이 오래됐습니다. 과제 목록에서 다시 여세요.</p>"), 403)
        if url.path == "/":
            return self._send(list_page(NOTES.get(query.get("note", ""), "")))
        if url.path == "/task":
            task = one("review_task", query.get("id", ""))
            if not task or task["status"] != "open":
                return self._send("", location="/")
            if form is None:
                return self._send(task_page(task))
            body, location = post_task(task, form)
            return self._send(body, location=location)
        if url.path == "/new":
            return self._send(new_page() if form is None else post_new(form))
        if url.path == "/spots":
            return self._send(spots_page() if form is None else post_spots(form))
        if url.path == "/place":
            return self._send(place_page() if form is None else post_place(form))
        self._send(page("없는 주소", ""), 404)

    def _safely(self, form: dict | None) -> None:
        try:
            self._route(form)
        except Exception as exc:               # 화면이 죽지 않게 오류 종류만 보인다
            self._send(page("오류", f"<div class='err'>{e(type(exc).__name__)}: 저장하지 못했습니다. "
                                    "터미널을 확인해 주세요.</div>"), 500)
            print("오류:", type(exc).__name__, file=sys.stderr)

    def do_GET(self) -> None:
        self._safely(None)

    def do_POST(self) -> None:
        size = min(int(self.headers.get("Content-Length") or 0), 200_000)
        raw = self.rfile.read(size).decode("utf-8", "replace")
        self._safely({k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-open", action="store_true")
    args = ap.parse_args()
    config.load_env()
    made = sum(manual.make_tasks(s) for s in CRAWL_SOURCES)
    print(f"새로 만든 사람 확인 과제 {made}건")
    server = HTTPServer(("127.0.0.1", args.port), Handler)
    address = f"http://127.0.0.1:{args.port}"
    print(f"운영 화면: {address}  (끝내려면 Ctrl+C)")
    if not args.no_open:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
