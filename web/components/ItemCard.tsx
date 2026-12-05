"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { formatDateTime, formatDay, formatRange, shownTime, weekday } from "@/lib/dates";
import { STATE_LABEL, UNKNOWN, isPrivate } from "@/lib/labels";
import { relevance, usePrefs } from "@/lib/relevance";
import { supabase } from "@/lib/supabase";
import type { DetailLine, Item, ItemLink } from "@/lib/types";
import Icon, { StarSticker } from "./Icon";
import ItemActions, { SaveButton } from "./ItemActions";
import { ItemBadges, md, statusOf } from "./ui";

const DAYS = ["일", "월", "화", "수", "목", "금", "토"];

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[4.5rem_1fr] gap-3 py-2 text-[16px]">
      <dt className="text-sub">{label}</dt>
      <dd className="min-w-0 whitespace-pre-line font-semibold">{children}</dd>
    </div>
  );
}

// 확인되지 않은 값은 비워 두지 않고 그렇게 적는다.
const orUnknown = (v: string | null | undefined) => (v ? v : <span className="font-normal text-sub">{UNKNOWN}</span>);

function days(start: string, end: string) {
  return Math.round((Date.parse(end) - Date.parse(start)) / 86400000) + 1;
}

/** 티켓의 버터 조각: 기간을 크게 보인다. 혜택은 신청 기한. */
function TicketTop({ item }: { item: Item }) {
  const s = item.start_date ?? item.end_date;
  const e = item.end_date ?? item.start_date;
  let kicker: string;
  let big: string;
  if (item.category === "benefit") {
    kicker = "신청 기한";
    // 기한 날짜가 없으면 원문의 기한 표기(예: '상시신청')가 짧을 때 그대로 크게 보인다.
    const stated = (item.time_text ?? "").split(/\n/)[0].trim();
    big = item.apply_end ? `${md(item.apply_end)}까지` : stated && stated.length <= 10 ? stated : "기한 확인 필요";
  } else if (s && e && days(s, e) > 60) {
    // 몇 달, 몇 해씩 이어지는 상설 행사는 끝나는 날을 크게 보인다.
    kicker = `${formatDay(s, true)}부터`;
    big = `${e.slice(0, 4) === s.slice(0, 4) ? "" : `${e.slice(2, 4)}.`}${md(e)}까지`;
  } else if (s && e) {
    // 한 주를 넘는 기간에 '화요일 ~ 목요일' 을 적으면 매주 화~목으로 읽혀서, 날수만 적는다.
    kicker = s === e ? `${DAYS[weekday(s)]}요일 · 하루` : days(s, e) <= 7 ? `${DAYS[weekday(s)]}요일 ~ ${DAYS[weekday(e)]}요일 · ${days(s, e)}일간` : `${days(s, e)}일간`;
    big = s === e ? md(s) : `${md(s)} – ${md(e)}`;
  } else {
    kicker = "기간";
    big = UNKNOWN;
  }
  return (
    <div className="rounded-t-card bg-butter px-4 pb-3 pt-3.5">
      <p className="text-[14px] font-bold text-butter-ink">{kicker}</p>
      <p className="font-print text-[34px] font-extrabold leading-[1.15] lg:text-[40px]">{big}</p>
    </div>
  );
}

/** 상세. 항목 한 건의 전체 정보 (docs/05 4장). */
export default function ItemCard({ item, onBack }: { item: Item; onBack: () => void }) {
  // 원문 주소와 상세 줄은 카드를 연 뒤에 받는다. 받기 전에는 '없다'고 적지 않고 불러오는 중으로 보인다.
  const [extra, setExtra] = useState<{ id: string; links: ItemLink[]; lines: DetailLine[] } | null>(null);
  const loading = extra?.id !== item.id;
  const links = loading ? [] : extra.links;
  const lines = loading ? [] : extra.lines;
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
      setExtra({ id: item.id, links: (l.data as ItemLink[]) ?? [], lines: (d.data as DetailLine[]) ?? [] });
    })();
    return () => {
      alive = false;
    };
  }, [item.id]);

  const latest = links.find((l) => l.role === "latest");
  const previous = links.filter((l) => l.role === "previous");
  const isBenefit = item.category === "benefit";
  const unconfirmed = item.verify_level === "unconfirmed";
  const band = isBenefit ? "bg-blue-soft" : isPrivate(item.category) ? "bg-poster-private" : "bg-poster-public";
  const tone = isBenefit || !isPrivate(item.category) ? "text-blue-text" : "text-apricot-ink";
  const apply = [
    item.apply_start || item.apply_end ? formatRange(item.apply_start, item.apply_end) : null,
    item.apply_method,
  ].filter(Boolean) as string[];

  return (
    <article className="flex h-full flex-col bg-ground">
      <div className="min-h-0 flex-1 overflow-y-auto">
        {/* 포스터 자리: 그림은 싣지 않는다. 종류만 적는다. */}
        <div className={`relative h-[180px] lg:h-[150px] ${band}`}>
          <button
            type="button"
            onClick={onBack}
            aria-label="목록으로"
            className="absolute left-3 top-3 grid h-11 w-11 place-items-center rounded-control bg-surface"
          >
            <Icon name="back" />
          </button>
          <p className={`grid h-[148px] place-items-center px-16 text-center text-[28px] font-extrabold leading-tight lg:h-[118px] lg:text-[26px] ${tone}`}>
            {(item.subtype ?? "").split(/[\/·,\s(]/)[0].slice(0, 8) || (isBenefit ? "혜택" : "행사")}
          </p>
        </div>

        <div className="-mt-8 space-y-3 px-3 pb-4">
          <section className="relative rounded-card bg-surface p-4">
            <ItemBadges item={item} status={statusOf(item)} />
            <h2 className="mt-2 text-[22px] font-extrabold leading-[1.3] tracking-[-0.5px]">{item.title}</h2>
            {unconfirmed ? (
              // 점선 = 아직 확정되지 않았다는 뜻. 색이 아니라 테두리와 문구로 알린다.
              <p className="mt-3 flex items-start gap-2 rounded-control border-[1.5px] border-dashed border-ink px-3 py-2.5 text-[15px] font-semibold leading-[1.5]">
                <Icon name="info" size={20} className="mt-0.5 shrink-0" />
                <span>
                  여러 곳에서 언급됐지만 주최 측 공지를 찾지 못했어요
                  <span className="block font-normal text-meta">언급 {item.mention_count}건을 근거로 실었어요. 일시·장소가 바뀔 수 있어요.</span>
                </span>
              </p>
            ) : (
              <p className="mt-1.5 text-[14px] leading-[1.5] text-meta">
                {isBenefit ? "공지확인: 공공기관이 등록한 혜택 정보예요" : "공지확인: 주최 측 공지나 공공기관 등록 정보와 일시·장소를 대조했어요"}
              </p>
            )}
            {item.state !== "active" && <p className="mt-1 text-[14px] text-meta">상태: {STATE_LABEL[item.state]}</p>}
            {item.caution && (
              <p className="mt-3 rounded-control bg-butter px-3 py-2 text-[15px] font-semibold text-butter-ink">{item.caution}</p>
            )}
            {reasons.length > 0 && (
              <p className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-line pt-3">
                <span className="mr-0.5 text-[14px] font-bold text-meta">내 관심과 맞아요</span>
                {reasons.map((r) => (
                  <span key={r} className="inline-flex h-[26px] items-center gap-1 rounded-tag bg-chip px-2 text-[14px] font-bold">
                    {r.startsWith("관심 스팟") && <StarSticker size={16} />}
                    {r}
                  </span>
                ))}
              </p>
            )}
          </section>

          <section className="rounded-card bg-surface">
            <TicketTop item={item} />
            <dl className="tear px-4 py-2">
              {isBenefit ? (
                <Row label="기한">{orUnknown(item.time_text)}</Row>
              ) : (
                <>
                  <Row label="일시">
                    {orUnknown(formatRange(item.start_date, item.end_date))}
                    {shownTime(item.time_text) && `\n${shownTime(item.time_text)}`}
                  </Row>
                  <Row label="장소">{orUnknown(item.place_text)}</Row>
                </>
              )}
              <Row label={isBenefit ? "지원" : "비용"}>{orUnknown(item.cost_text)}</Row>
              <Row label="주최">{orUnknown(item.organizer)}</Row>
              <Row label="대상">
                {/* 대상 요건은 원문 인용으로 보인다. 자격을 판정하지 않는다. */}
                {item.target_text ? (
                  <blockquote className="border-l-2 border-dash pl-3 font-normal">{item.target_text}</blockquote>
                ) : (
                  orUnknown(null)
                )}
              </Row>
              <Row label="신청">
                {apply.length ? (
                  <>
                    {apply[0]}
                    {apply[1] && <span className="block font-normal text-meta">{apply[1]}</span>}
                  </>
                ) : (
                  orUnknown(null)
                )}
              </Row>
              {isBenefit && item.place_text && <Row label="접수">{item.place_text}</Row>}
              <Row label="문의">{orUnknown(item.contact)}</Row>
            </dl>
          </section>

          {!isBenefit && (
            <section className="rounded-card bg-surface p-4">
              <h3 className="mb-2.5 flex items-center gap-2 text-[16px] font-bold">
                <Icon name="calendar" size={20} /> 캘린더로 내보내기
              </h3>
              <ItemActions item={item} />
            </section>
          )}

          <section className="rounded-card bg-surface p-4">
            <h3 className="text-[17px] font-bold">상세 내용</h3>
            {loading ? (
              <p className="mt-2 text-[16px] text-sub" role="status">
                불러오는 중…
              </p>
            ) : lines.length ? (
              <ul className="mt-2 space-y-1 text-[16px] leading-[1.65]">
                {lines.map((l) => (
                  <li key={l.ord}>{l.sentence}</li>
                ))}
              </ul>
            ) : (
              // 소개가 그림으로만 올라온 공지는 글로 옮길 내용이 없다. 지어내지 않고 원문으로 보낸다.
              <p className="mt-2 text-[16px] leading-[1.6] text-sub">
                {UNKNOWN}. 받은 정보에 소개 글이 없어요.
                {latest && (
                  <>
                    {" "}
                    <a href={latest.url} target="_blank" rel="noopener noreferrer" className="font-bold text-blue-text underline">
                      {unconfirmed ? "언급된 글에서 보기" : "원문 공지에서 보기"}
                    </a>
                  </>
                )}
              </p>
            )}
          </section>


          <section className="px-1 text-[14px] text-meta">
            <p className="font-bold text-ink">
              참여 전 원문을 확인하세요
              {latest && (
                <a href={latest.url} target="_blank" rel="noopener noreferrer" className="ml-2 text-blue-text underline">
                  {unconfirmed ? "언급된 글 보기" : "원문 공지 보기"}
                </a>
              )}
            </p>
            <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
              <span className="inline-flex items-center gap-1.5">
                <Icon name="clock" size={18} /> 최종 확인 {formatDateTime(item.last_verified_at)}
              </span>
              {item.manual_checked_on && <span>· 사람이 점검한 날 {formatDay(item.manual_checked_on)}</span>}
              <Link href={`/report?kind=wrong_info&item=${item.id}`} className="ml-auto underline">
                틀린 정보 신고
              </Link>
            </p>
            {!loading && !latest && <p className="mt-1">원문 주소: 확인되지 않음</p>}
            {!isBenefit && (
              <p className="mt-1">
                포스터: {item.poster_status === "missing" ? "미확인" : "원문에서 볼 수 있어요"}
              </p>
            )}
            {previous.length > 0 && (
              <p className="mt-1">
                {previous.map((p, i) => (
                  <a key={p.url} href={p.url} target="_blank" rel="noopener noreferrer" className="mr-2 underline">
                    이전 공지 {previous.length > 1 ? i + 1 : ""}
                  </a>
                ))}
              </p>
            )}
            <p className="mt-2">
              <Link href={`/report?kind=correction&item=${item.id}`} className="underline">
                주최 측이신가요? 정정·공식 공지 등록·게시 중단 요청
              </Link>
            </p>
          </section>
        </div>
      </div>

      <div className="relative flex shrink-0 gap-2 border-t border-line bg-surface p-3">
        <SaveButton item={item} className={`h-[52px] ${latest || loading ? "" : "flex-1"}`} />
        {loading && (
          <span className="flex h-[52px] flex-1 items-center justify-center rounded-control bg-chip text-[15px] text-sub" role="status">
            원문 주소 불러오는 중…
          </span>
        )}
        {latest &&
          (unconfirmed ? (
            // 주최 측 공지가 없으므로 주 단추 모양을 쓰지 않는다.
            <a href={latest.url} target="_blank" rel="noopener noreferrer" className="flex h-[52px] flex-1 items-center justify-center gap-2 rounded-control bg-surface text-[16px] font-bold shadow-[inset_0_0_0_1.5px_var(--color-ink)]">
              언급된 글 보기 <Icon name="arrow" size={20} />
            </a>
          ) : (
            <a
              href={latest.url}
              target="_blank"
              rel="noopener noreferrer"
              className="press flex h-[52px] flex-1 items-center justify-center gap-2 rounded-control bg-blue text-[16px] font-bold text-white shadow-[inset_0_0_0_1.5px_var(--color-ink),3px_3px_0_var(--color-ink)]"
            >
              원문 공지 보기 <Icon name="arrow" size={20} />
            </a>
          ))}
      </div>
    </article>
  );
}
