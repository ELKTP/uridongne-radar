"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { formatDateTime, formatDay, formatRange } from "@/lib/dates";
import { CATEGORY_LABEL, STATE_LABEL, UNKNOWN, VERIFY_LABEL, isPrivate } from "@/lib/labels";
import { relevance, usePrefs } from "@/lib/relevance";
import { supabase } from "@/lib/supabase";
import type { DetailLine, Item, ItemLink } from "@/lib/types";
import ItemActions from "./ItemActions";

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[5.5rem_1fr] gap-3 border-t border-line py-3 text-sm">
      <dt className="text-muted">{label}</dt>
      <dd className="min-w-0 whitespace-pre-line">{children}</dd>
    </div>
  );
}

const orUnknown = (v: string | null | undefined) =>
  v ? v : <span className="text-muted">{UNKNOWN}</span>;

/** 상세 카드. 항목 한 건의 전체 정보 (docs/05 4장). */
export default function ItemCard({ item, onBack }: { item: Item; onBack: () => void }) {
  const [links, setLinks] = useState<ItemLink[]>([]);
  const [lines, setLines] = useState<DetailLine[]>([]);
  const reasons = relevance(item, usePrefs()).reasons;

  useEffect(() => {
    let alive = true;
    (async () => {
      const db = supabase();
      const [l, d] = await Promise.all([
        db.from("item_link").select("url,role,checked_at").eq("item_id", item.id),
        db.from("detail_line").select("ord,kind,sentence").eq("item_id", item.id).order("ord"),
      ]);
      if (!alive) return;
      setLinks((l.data as ItemLink[]) ?? []);
      setLines((d.data as DetailLine[]) ?? []);
    })();
    return () => {
      alive = false;
    };
  }, [item.id]);

  const latest = links.find((l) => l.role === "latest");
  const previous = links.filter((l) => l.role === "previous");
  const isBenefit = item.category === "benefit";
  const unconfirmed = item.verify_level === "unconfirmed";
  const tone = isPrivate(item.category) ? "text-private" : "text-public";

  const apply = [
    item.apply_start || item.apply_end
      ? `신청 기간: ${formatRange(item.apply_start, item.apply_end)}`
      : null,
    item.apply_method ? `신청 방법: ${item.apply_method}` : null,
  ].filter(Boolean);

  return (
    <article className="flex h-full flex-col">
      <div className="flex items-center gap-2 border-b border-line px-4 py-2">
        <button
          type="button"
          onClick={onBack}
          className="rounded-md px-2 py-1 text-sm text-muted hover:bg-paper"
        >
          ← 목록
        </button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-6">
        {item.caution && (
          <p className="mt-3 rounded-md bg-warn-soft px-3 py-2 text-sm text-warn">{item.caution}</p>
        )}

        <p className={`mt-4 text-xs font-semibold ${tone}`}>
          {CATEGORY_LABEL[item.category]} ·{" "}
          <span
            className={
              unconfirmed ? "border border-dashed border-ink px-1 text-ink" : undefined
            }
          >
            {VERIFY_LABEL[item.verify_level]}
          </span>
          {unconfirmed && ` · 근거 언급 ${item.mention_count}건`}
          {item.state !== "active" && ` · ${STATE_LABEL[item.state]}`}
        </p>
        <h2 className="mt-1 text-lg font-bold leading-snug">{item.title}</h2>
        <ItemActions item={item} />

        {unconfirmed && (
          <p className="mt-2 text-sm text-muted">
            주최 측 공지는 찾지 못했고, 여러 곳의 언급을 근거로 실었습니다.
          </p>
        )}

        <dl className="mt-4">
          {reasons.length > 0 && <Row label="나와의 관련">{reasons.join(" · ")} 일치</Row>}
          {isBenefit ? (
            <Row label="신청 기한">{orUnknown(item.time_text)}</Row>
          ) : (
            <Row label="일시·장소">
              <div>{orUnknown(formatRange(item.start_date, item.end_date))}</div>
              <div>
                운영 시간: {orUnknown(item.time_text)}
              </div>
              <div>장소: {orUnknown(item.place_text)}</div>
            </Row>
          )}

          <Row label="신청·비용">
            <div>
              {isBenefit ? "지원 유형" : "비용"}: {orUnknown(item.cost_text)}
            </div>
            {apply.length ? apply.map((a) => <div key={a}>{a}</div>) : (
              <div>신청: {orUnknown(null)}</div>
            )}
            {isBenefit && item.place_text && <div>접수 기관: {item.place_text}</div>}
          </Row>

          <Row label="대상 요건">
            {item.target_text ? (
              <blockquote className="border-l-2 border-line pl-3">{item.target_text}</blockquote>
            ) : (
              orUnknown(null)
            )}
          </Row>

          <Row label="상세 내용">
            {lines.length ? (
              <ul className="space-y-1">
                {lines.map((l) => (
                  <li key={l.ord}>{l.sentence}</li>
                ))}
              </ul>
            ) : (
              orUnknown(null)
            )}
          </Row>

          <Row label="주최·문의">
            <div>주최·주관: {orUnknown(item.organizer)}</div>
            <div>문의: {orUnknown(item.contact)}</div>
          </Row>

          {!isBenefit && (
            <Row label="대표 포스터">
              {item.poster_status === "missing" ? (
                <span className="text-muted">포스터 미확인</span>
              ) : latest ? (
                <a
                  href={latest.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="underline"
                >
                  원문에서 포스터 보기
                </a>
              ) : (
                <span className="text-muted">원문에서 포스터 보기</span>
              )}
            </Row>
          )}
        </dl>

        <section className="mt-2 rounded-lg border border-line bg-paper p-3 text-sm">
          <p className="font-semibold">참여 전 원문을 확인하세요</p>
          <p className="mt-1 text-muted">
            최종 확인: {formatDateTime(item.last_verified_at)}
            {item.manual_checked_on && ` · 사람이 점검한 날: ${formatDay(item.manual_checked_on)}`}
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            {latest ? (
              <a
                href={latest.url}
                target="_blank"
                rel="noopener noreferrer"
                className="rounded-md bg-ink px-3 py-2 font-semibold text-white"
              >
                원문 보기 ↗
              </a>
            ) : (
              <span className="rounded-md border border-line px-3 py-2 text-muted">
                원문 확인 불가
              </span>
            )}
            <Link
              href={`/report?kind=wrong_info&item=${item.id}`}
              className="rounded-md border border-line bg-surface px-3 py-2"
            >
              틀린 정보 신고
            </Link>
          </div>
          {previous.length > 0 && (
            <ul className="mt-3 space-y-1 text-muted">
              {previous.map((p) => (
                <li key={p.url}>
                  <a href={p.url} target="_blank" rel="noopener noreferrer" className="underline">
                    이전 공지
                  </a>
                </li>
              ))}
            </ul>
          )}
        </section>

        <p className="mt-4 text-sm">
          <Link href={`/report?kind=correction&item=${item.id}`} className="text-muted underline">
            주최 측이신가요? 정정·공식 공지 등록·게시 중단 요청
          </Link>
        </p>
      </div>
    </article>
  );
}
