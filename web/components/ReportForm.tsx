"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { formatDateTime } from "@/lib/dates";
import { supabase } from "@/lib/supabase";
import { BTN_LINE, BTN_PRIMARY, BTN_QUIET, ErrorLine, Field } from "./ui";

const KINDS = [
  { key: "missing_event", label: "제보", note: "빠진 행사·혜택을 알려요", table: "report" },
  { key: "wrong_info", label: "틀린 정보 신고", note: "날짜·장소 등이 달라요", table: "report" },
  { key: "correction", label: "정정 요청", note: "주최 측", table: "organizer_request" },
  { key: "official_url", label: "공식 공지 등록", note: "주최 측", table: "organizer_request" },
  { key: "takedown", label: "게시 중단 요청", note: "주최 측", table: "organizer_request" },
] as const;
type KindKey = (typeof KINDS)[number]["key"];

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** 접수 양식 하나: 빠진 행사, 틀린 정보, 주최 측 요청. 접수만 하고, 내용은 운영자만 본다. */
export default function ReportForm() {
  // 브라우저에서만 그려지는 화면이라 주소를 바로 읽는다 (components/client.tsx).
  const [params] = useState(() => new URLSearchParams(window.location.search));
  const paramKind = params.get("kind");
  const paramItem = params.get("item");
  const itemId = paramItem && UUID.test(paramItem) ? paramItem : null;

  const [kind, setKind] = useState<KindKey>(KINDS.some((x) => x.key === paramKind) ? (paramKind as KindKey) : "missing_event");
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [body, setBody] = useState("");
  const [contact, setContact] = useState("");
  const [status, setStatus] = useState<"idle" | "sending" | "done" | "error">("idle");
  const [errors, setErrors] = useState<{ body?: string; url?: string; contact?: string }>({});
  const [sentAt, setSentAt] = useState("");

  useEffect(() => {
    if (!itemId) return;
    supabase()
      .from("item")
      .select("title")
      .eq("id", itemId)
      .maybeSingle()
      .then(({ data }) => data?.title && setName(data.title));
  }, [itemId]);

  const meta = KINDS.find((k) => k.key === kind)!;
  const isOrganizer = meta.table === "organizer_request";
  const needsUrl = kind === "missing_event" || kind === "official_url";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const found = {
      body: !needsUrl && !body.trim() ? "내용을 적어 주세요" : undefined,
      url: needsUrl && !/^https?:\/\/\S+\.\S+/.test(url.trim()) ? "https:// 로 시작하는 주소를 적어 주세요" : undefined,
      contact: isOrganizer && !contact.trim() ? "결과를 알릴 연락처를 적어 주세요" : undefined,
    };
    setErrors(found);
    if (found.body || found.url || found.contact) return;
    setStatus("sending");
    // 항목과 이어지지 않은 제보는 적어 준 이름을 내용 앞에 붙인다.
    const text = [name.trim() && !itemId ? `이름: ${name.trim()}` : "", body.trim()].filter(Boolean).join("\n");
    const row: Record<string, string | null> = isOrganizer
      ? { item_id: itemId, kind, contact: contact.trim(), body: [url.trim() ? `주소: ${url.trim()}` : "", text].filter(Boolean).join("\n") }
      : { item_id: itemId, kind, url: url.trim() || null, body: text || null };
    const { error } = await supabase().from(meta.table).insert(row);
    setSentAt(new Date().toISOString());
    setStatus(error ? "error" : "done");
  }

  function again() {
    setBody("");
    setUrl("");
    setStatus("idle");
  }

  if (status === "done") {
    return (
      <div className="rounded-card bg-surface p-5">
        <span className="inline-flex h-11 -rotate-6 items-center rounded-cell bg-butter px-3 font-print text-[22px] font-extrabold shadow-[inset_0_0_0_2px_var(--color-ink)]">접수</span>
        <h2 className="mt-4 text-[22px] font-extrabold">{kind === "missing_event" ? "제보를 보냈어요" : kind === "wrong_info" ? "신고를 보냈어요" : "요청을 보냈어요"}</h2>
        <p className="mt-1.5 text-[16px] leading-[1.6] text-meta">
          {isOrganizer
            ? "접수 후 24시간 안에 처리하고, 남기신 연락처로 결과를 알려 드려요."
            : "운영자가 원문을 다시 확인해요. 틀린 정보는 24시간 안에 고쳐요."}
        </p>
        <dl className="mt-4 space-y-1 rounded-control bg-chip p-3.5 text-[15px]">
          {(
            [
              ["종류", isOrganizer ? `주최 측 ${meta.label}` : meta.label],
              ["대상", name.trim() || "적지 않음"],
              ["보낸 때", formatDateTime(sentAt)],
            ] as const
          ).map(([k, v]) => (
            <div key={k} className="grid grid-cols-[4.5rem_1fr] gap-2">
              <dt className="text-sub">{k}</dt>
              <dd className="font-semibold">{v}</dd>
            </div>
          ))}
        </dl>
        <div className="mt-4 grid grid-cols-2 gap-2">
          <Link href="/" className={BTN_LINE}>
            지도로 돌아가기
          </Link>
          <button type="button" onClick={again} className={BTN_QUIET}>
            하나 더 보내기
          </button>
        </div>
      </div>
    );
  }

  const radio = (k: (typeof KINDS)[number], small = false) => {
    const on = kind === k.key;
    return (
      <label
        key={k.key}
        className={`flex cursor-pointer gap-2.5 rounded-control p-3 has-[:focus-visible]:outline has-[:focus-visible]:outline-[3px] has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-blue ${
          on ? "bg-blue-soft shadow-[inset_0_0_0_1.5px_var(--color-ink)]" : "bg-surface shadow-[inset_0_0_0_1px_var(--color-input-line)]"
        }`}
      >
        <input type="radio" name="kind" value={k.key} checked={on} onChange={() => setKind(k.key)} className="sr-only" />
        <span aria-hidden="true" className={`mt-0.5 h-5 w-5 shrink-0 rounded-full bg-surface ${on ? "shadow-[inset_0_0_0_6px_var(--color-blue)]" : "shadow-[inset_0_0_0_1.5px_var(--color-input-line)]"}`} />
        <span className="min-w-0">
          <span className={`block font-bold ${small ? "text-[15px]" : "text-[16px]"}`}>{k.label}</span>
          {!small && <span className="block text-[14px] leading-[1.45] text-meta">{k.note}</span>}
        </span>
      </label>
    );
  };

  return (
    <form onSubmit={submit} noValidate className="space-y-4 rounded-card bg-surface p-4 lg:p-5">
      <fieldset>
        <legend className="mb-1.5 text-[15px] font-bold">종류</legend>
        <div className="grid grid-cols-2 gap-2">{KINDS.slice(0, 2).map((k) => radio(k))}</div>
        <p className="mb-1.5 mt-3 text-[14px] text-sub">주최 측이신가요?</p>
        <div className="grid gap-2 sm:grid-cols-3">{KINDS.slice(2).map((k) => radio(k, true))}</div>
      </fieldset>

      <Field label="행사·혜택 이름" optional={!itemId}>
        <input value={name} onChange={(e) => setName(e.target.value)} readOnly={Boolean(itemId)} maxLength={100} className={`field ${itemId ? "bg-chip" : ""}`} />
      </Field>

      <Field label={kind === "missing_event" ? "어떤 행사·혜택인가요" : kind === "wrong_info" ? "무엇이 다른가요" : "요청 내용"} optional={needsUrl} error={errors.body}>
        <textarea
          value={body}
          onChange={(e) => setBody(e.target.value)}
          maxLength={2000}
          placeholder={kind === "wrong_info" ? "예) 종료 시간이 21시가 아니라 22시예요. “다녀왔는데 달랐다”도 받아요." : ""}
          className={`field ${errors.body ? "field-error" : ""}`}
        />
      </Field>

      <Field
        label="근거가 되는 주소"
        optional={!needsUrl}
        error={errors.url}
        help={kind === "missing_event" ? "주최 측 공지나 안내 글의 주소를 적어 주세요. 주소가 없는 제보는 싣기 어려워요." : "주최 측 공지 주소가 있으면 확인이 빨라요."}
      >
        <input type="url" inputMode="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://" className={`field ${errors.url ? "field-error" : ""}`} />
      </Field>

      {isOrganizer && (
        <Field label="연락처 (기관 전화나 이메일)" error={errors.contact} help="처리 결과를 알리는 데만 쓰고, 화면에 공개하지 않아요.">
          <input value={contact} onChange={(e) => setContact(e.target.value)} maxLength={200} className={`field ${errors.contact ? "field-error" : ""}`} />
        </Field>
      )}

      <p className="text-[14px] leading-[1.5] text-sub">주민등록번호, 계좌번호, 다른 사람의 개인정보는 적지 마세요.</p>
      {status === "error" && <ErrorLine>보내지 못했어요. 잠시 뒤 다시 눌러 주세요.</ErrorLine>}
      <button type="submit" disabled={status === "sending"} className={`${BTN_PRIMARY} w-full`}>
        {status === "sending" ? "보내는 중…" : "보내기"}
      </button>
    </form>
  );
}
