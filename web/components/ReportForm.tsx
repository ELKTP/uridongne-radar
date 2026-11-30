"use client";

import { useEffect, useState } from "react";
import { supabase } from "@/lib/supabase";

const KINDS = [
  { key: "missing_event", label: "빠진 행사 알려주기", table: "report" },
  { key: "wrong_info", label: "틀린 정보 신고", table: "report" },
  { key: "correction", label: "주최 측: 정정 요청", table: "organizer_request" },
  { key: "official_url", label: "주최 측: 공식 공지 주소 등록", table: "organizer_request" },
  { key: "takedown", label: "주최 측: 게시 중단 요청", table: "organizer_request" },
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

  const [kind, setKind] = useState<KindKey>(
    KINDS.some((x) => x.key === paramKind) ? (paramKind as KindKey) : "missing_event",
  );
  const [itemTitle, setItemTitle] = useState<string | null>(null);
  const [url, setUrl] = useState("");
  const [body, setBody] = useState("");
  const [contact, setContact] = useState("");
  const [status, setStatus] = useState<"idle" | "sending" | "done" | "error">("idle");

  useEffect(() => {
    if (!itemId) return;
    supabase()
      .from("item")
      .select("title")
      .eq("id", itemId)
      .maybeSingle()
      .then(({ data }) => setItemTitle(data?.title ?? null));
  }, [itemId]);

  const meta = KINDS.find((k) => k.key === kind)!;
  const isOrganizer = meta.table === "organizer_request";
  const needsUrl = kind === "missing_event" || kind === "official_url";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setStatus("sending");
    const text = [url.trim() ? `주소: ${url.trim()}` : "", body.trim()].filter(Boolean).join("\n");
    const row: Record<string, string | null> = isOrganizer
      ? { item_id: itemId, kind, contact: contact.trim(), body: text }
      : { item_id: itemId, kind, url: url.trim() || null, body: body.trim() || null };
    const { error } = await supabase().from(meta.table).insert(row);
    setStatus(error ? "error" : "done");
  }

  if (status === "done") {
    return (
      <div className="rounded-lg border border-line bg-surface p-5">
        <p className="font-semibold">접수했습니다.</p>
        <p className="mt-1 text-sm text-muted">
          {isOrganizer
            ? "접수 후 24시간 안에 처리하고, 남기신 연락처로 결과를 알려 드립니다."
            : "운영자가 원문을 다시 확인합니다. 틀린 정보는 24시간 안에 고칩니다."}
        </p>
      </div>
    );
  }

  const field = "mt-1 w-full rounded-md border border-line bg-surface px-3 py-2 text-sm";

  return (
    <form onSubmit={submit} className="space-y-4 rounded-lg border border-line bg-surface p-5">
      <label className="block text-sm font-semibold">
        무엇을 알려 주시나요?
        <select value={kind} onChange={(e) => setKind(e.target.value as KindKey)} className={field}>
          {KINDS.map((k) => (
            <option key={k.key} value={k.key}>
              {k.label}
            </option>
          ))}
        </select>
      </label>

      {itemId && (
        <p className="rounded-md bg-paper px-3 py-2 text-sm">
          대상 항목: {itemTitle ?? "불러오는 중…"}
        </p>
      )}

      <label className="block text-sm font-semibold">
        원문 주소 {needsUrl ? "" : "(있으면)"}
        <input
          type="url"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          required={needsUrl}
          placeholder="https://"
          className={field}
        />
        {kind === "missing_event" && (
          <span className="mt-1 block text-xs font-normal text-muted">
            주최 측 공지나 안내 글의 주소를 적어 주세요. 주소가 없는 제보는 근거 없는 언급으로
            다룹니다.
          </span>
        )}
      </label>

      <label className="block text-sm font-semibold">
        내용
        <textarea
          value={body}
          onChange={(e) => setBody(e.target.value)}
          required={!needsUrl}
          rows={4}
          maxLength={2000}
          placeholder={
            kind === "wrong_info" ? "어디가 어떻게 다른지 적어 주세요. “다녀왔는데 달랐다”도 받습니다." : ""
          }
          className={field}
        />
      </label>

      {isOrganizer && (
        <label className="block text-sm font-semibold">
          연락처 (기관 전화나 이메일)
          <input
            value={contact}
            onChange={(e) => setContact(e.target.value)}
            required
            maxLength={200}
            className={field}
          />
          <span className="mt-1 block text-xs font-normal text-muted">
            처리 결과를 알리는 데만 쓰고, 화면에 공개하지 않습니다.
          </span>
        </label>
      )}

      <p className="text-xs text-muted">
        주민등록번호, 계좌번호, 다른 사람의 개인정보는 적지 마세요.
      </p>

      {status === "error" && (
        <p className="text-sm text-private">접수하지 못했습니다. 잠시 뒤 다시 시도해 주세요.</p>
      )}

      <button
        type="submit"
        disabled={status === "sending"}
        className="rounded-md bg-ink px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
      >
        {status === "sending" ? "보내는 중…" : "보내기"}
      </button>
    </form>
  );
}
