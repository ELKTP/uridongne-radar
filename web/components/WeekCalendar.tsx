"use client";

import { useEffect, useMemo, useState } from "react";
import { useUser } from "@/lib/auth";
import { addDays, todayKST, weekday } from "@/lib/dates";
import { isPrivate } from "@/lib/labels";
import { useRegion } from "@/lib/region";
import { supabase } from "@/lib/supabase";
import { ITEM_COLUMNS, type Item } from "@/lib/types";
import DetailDrawer from "./DetailDrawer";
import { Band, Chip, ErrorBox, Poster, Skeleton, isFree, mdw } from "./ui";

const DAYS = ["월", "화", "수", "목", "금", "토", "일"];
const SHOW = 6; // 하루에 먼저 보이는 건수

/** 그날 열리는 행사. 그날 시작하는 것이 앞, 그다음은 기간이 짧은 것. (몇 해씩 이어지는 상설 행사가 위를 덮지 않게) */
function onDay(items: Item[], day: string): Item[] {
  const span = (it: Item) => Date.parse(it.end_date ?? it.start_date ?? day) - Date.parse(it.start_date ?? it.end_date ?? day);
  return items
    .filter((it) => (it.start_date ?? it.end_date ?? "") <= day && (it.end_date ?? it.start_date ?? "") >= day)
    .sort((a, b) => Number(b.start_date === day) - Number(a.start_date === day) || span(a) - span(b) || a.title.localeCompare(b.title));
}

function DayCard({ item, day, today, onOpen }: { item: Item; day: string; today: string; onOpen: (i: Item) => void }) {
  const status = day < today ? "종료" : day === today ? "진행 중" : item.start_date === day ? "시작" : "진행 예정";
  return (
    <button
      type="button"
      onClick={() => onOpen(item)}
      className={`flex w-full gap-3 rounded-[14px] bg-surface p-2.5 text-left lg:flex-col lg:gap-2 ${
        item.verify_level === "unconfirmed" ? "outline-dashed outline-[1.5px] -outline-offset-1 outline-ink" : ""
      }`}
    >
      <Poster item={item} past={day < today} className="h-[72px] w-[72px] lg:h-12 lg:w-full" />
      <span className="min-w-0 flex-1">
        <span className="block text-[14px] font-bold text-blue-text">
          {item.time_text ? `${item.time_text.split("\n")[0].slice(0, 16)} · ` : ""}
          {status}
        </span>
        <span className="block line-clamp-2 text-[16px] font-bold leading-[1.3] tracking-[-0.3px]">{item.title}</span>
        <span className="block line-clamp-1 text-[14px] text-meta">
          {item.place_text ?? "장소 확인되지 않음"} · {isPrivate(item.category) ? "민간" : "공공"}
          {isFree(item) ? " · 무료" : ""}
          {item.verify_level === "unconfirmed" ? " · 공지 확인불가" : ""}
        </span>
      </span>
    </button>
  );
}

/** 주간 캘린더: 한 주(월~일)의 행사를 날짜별로 본다. 찜한 행사가 있는 날에는 도장을 찍는다. */
export default function WeekCalendar() {
  const view = useRegion();
  const user = useUser();
  const regionKey = view.ids.join(",");
  const today = todayKST();
  const [offset, setOffset] = useState(0);
  const [kind, setKind] = useState<"all" | "public" | "private">("all");
  const monday = addDays(today, -((weekday(today) + 6) % 7) + offset * 7);
  const week = useMemo(() => DAYS.map((_, i) => addDays(monday, i)), [monday]);
  const [picked, setPicked] = useState(today);
  const day = week.includes(picked) ? picked : week[0];
  const [items, setItems] = useState<Item[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [saved, setSaved] = useState<Set<string>>(new Set());
  const [more, setMore] = useState<Set<string>>(new Set());
  const [open, setOpen] = useState<Item | null>(null);

  useEffect(() => {
    let alive = true;
    (async () => {
      const { data, error } = await supabase()
        .from("item")
        .select(ITEM_COLUMNS)
        .in("region_id", regionKey.split(","))
        .neq("category", "benefit")
        .in("state", ["active", "changed", "expired"])
        .lte("start_date", addDays(monday, 6))
        .gte("end_date", monday)
        .order("start_date", { ascending: false })
        .limit(1000);
      if (!alive) return;
      setFailed(Boolean(error));
      setItems((data as unknown as Item[]) ?? []);
      setMore(new Set());
    })();
    return () => {
      alive = false;
    };
  }, [regionKey, monday]);

  useEffect(() => {
    if (!user) return;
    let alive = true;
    supabase()
      .from("saved_item")
      .select("item_id")
      .then(({ data }) => alive && setSaved(new Set((data ?? []).map((r) => r.item_id as string))));
    return () => {
      alive = false;
    };
  }, [user]);

  const shown = useMemo(
    () => (items ?? []).filter((it) => kind === "all" || (kind === "private") === isPrivate(it.category)),
    [items, kind],
  );
  const byDay = useMemo(() => new Map(week.map((d) => [d, onDay(shown, d)])), [week, shown]);
  const stamped = (d: string) => (byDay.get(d) ?? []).some((it) => saved.has(it.id));
  const KIND = { all: "공공·민간 전체", public: "공공만", private: "민간만" } as const;

  const dayList = (d: string, limit: number) => {
    const all = byDay.get(d) ?? [];
    const rows = more.has(d) ? all : all.slice(0, limit);
    return (
      <>
        <ul className="space-y-2.5">
          {rows.map((it) => (
            <li key={it.id}>
              <DayCard item={it} day={d} today={today} onOpen={setOpen} />
            </li>
          ))}
        </ul>
        {all.length > rows.length && (
          <button
            type="button"
            onClick={() => setMore(new Set([...more, d]))}
            className="mt-2 h-11 w-full rounded-control bg-surface text-[15px] font-bold shadow-[inset_0_0_0_1px_var(--color-input-line)]"
          >
            {all.length - rows.length}건 더 보기
          </button>
        )}
        {items !== null && all.length === 0 && <p className="px-1 py-2 text-[14px] text-meta">이날은 행사가 없어요.</p>}
      </>
    );
  };

  return (
    <div className="relative h-full overflow-hidden">
      <div className="h-full overflow-y-auto">
        <Band
          tone="butter"
          kicker={`${view.label} · ${mdw(week[0])}~${mdw(week[6])}`}
          title={offset === 0 ? "이번 주 캘린더" : offset === 1 ? "다음 주 캘린더" : offset === -1 ? "지난 주 캘린더" : "주간 캘린더"}
        >
          <Chip on={false} onClick={() => setOffset(offset - 1)}>
            이전 주
          </Chip>
          {offset !== 0 && (
            <Chip on={false} onClick={() => setOffset(0)}>
              이번 주
            </Chip>
          )}
          <Chip on={false} onClick={() => setOffset(offset + 1)}>
            다음 주
          </Chip>
          <Chip on={kind !== "all"} onClick={() => setKind(kind === "all" ? "public" : kind === "public" ? "private" : "all")}>
            {KIND[kind]}
          </Chip>
        </Band>

        {/* 모바일: 요일 줄 + 고른 날의 목록 */}
        <div className="lg:hidden">
          <div className="grid grid-cols-7 gap-1 border-b-2 border-dashed border-ink bg-butter px-2 pb-3">
            {week.map((d, i) => {
              const isToday = d === today;
              const count = byDay.get(d)?.length ?? 0;
              return (
                <button
                  key={d}
                  type="button"
                  aria-pressed={d === day}
                  aria-label={`${mdw(d)} ${count}건`}
                  onClick={() => setPicked(d)}
                  className={`relative flex h-[68px] flex-col items-center justify-center rounded-poster ${
                    isToday
                      ? "-rotate-2 bg-surface shadow-[inset_0_0_0_1.5px_var(--color-ink),3px_3px_0_var(--color-ink)]"
                      : d < today
                        ? ""
                        : "bg-surface"
                  } ${d === day && !isToday ? "shadow-[inset_0_0_0_2px_var(--color-ink)]" : ""}`}
                >
                  <span className="text-[13px] font-semibold">{isToday ? "오늘" : DAYS[i]}</span>
                  <span className={`font-print ${isToday ? "text-[24px] font-black" : "text-[18px] font-extrabold"}`}>{Number(d.slice(8))}</span>
                  {count > 0 && <span className="h-1.5 w-1.5 rounded-full bg-blue" />}
                  {stamped(d) && (
                    <span className="absolute -bottom-2 -right-1 grid h-8 w-8 -rotate-[10deg] place-items-center rounded-full bg-surface text-[13px] font-bold text-blue-text shadow-[inset_0_0_0_1.5px_#1750c4]">
                      찜
                    </span>
                  )}
                </button>
              );
            })}
          </div>
          <div className="space-y-3 px-4 py-4">
            {failed && (
              <ErrorBox title="목록을 불러오지 못했어요" onRetry={() => window.location.reload()}>
                인터넷 연결을 확인하고 다시 시도해 주세요.
              </ErrorBox>
            )}
            {items === null && !failed && <Skeleton />}
            <h2 className="text-[18px] font-bold">
              {day === today ? "오늘 " : day === addDays(today, 1) ? "내일 " : ""}
              {mdw(day)} · {byDay.get(day)?.length ?? 0}건
            </h2>
            {dayList(day, 10)}
          </div>
        </div>

        {/* PC: 요일 7칸 */}
        <div className="hidden overflow-x-auto px-8 py-6 lg:block">
          {failed && (
              <ErrorBox title="목록을 불러오지 못했어요" onRetry={() => window.location.reload()}>
                인터넷 연결을 확인하고 다시 시도해 주세요.
              </ErrorBox>
            )}
          <div className="grid min-w-[1120px] grid-cols-7 gap-3">
            {week.map((d, i) => {
              const isToday = d === today;
              return (
                <section key={d} aria-label={mdw(d)}>
                  <h2
                    className={`relative mb-3 flex items-center gap-2 rounded-cell px-3 ${
                      isToday ? "h-14 -rotate-2 bg-surface shadow-[inset_0_0_0_1.5px_var(--color-ink),4px_4px_0_var(--color-ink)]" : "h-11"
                    }`}
                  >
                    <span className="text-[15px] font-bold">{isToday ? "오늘" : DAYS[i]}</span>
                    <span className={`font-print font-extrabold ${isToday ? "text-[30px]" : "text-[20px]"}`}>{Number(d.slice(8))}</span>
                    <span className="ml-auto text-[14px] text-meta">{byDay.get(d)?.length ?? 0}건</span>
                    {stamped(d) && (
                      <span className="absolute -right-1 -top-2 grid h-8 w-8 -rotate-[10deg] place-items-center rounded-full bg-surface text-[13px] font-bold text-blue-text shadow-[inset_0_0_0_1.5px_#1750c4]">
                        찜
                      </span>
                    )}
                  </h2>
                  {dayList(d, SHOW)}
                </section>
              );
            })}
          </div>
          {items === null && <p className="mt-4 text-[15px] text-meta">불러오는 중…</p>}
        </div>
      </div>
      <DetailDrawer item={open} onClose={() => setOpen(null)} />
    </div>
  );
}
