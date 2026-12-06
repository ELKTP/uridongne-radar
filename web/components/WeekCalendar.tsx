"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useUser } from "@/lib/auth";
import { addDays, opensWithin, shownTime, todayKST, weekday } from "@/lib/dates";
import { isPrivate } from "@/lib/labels";
import { mergeSame } from "@/lib/merge";
import { useRegion } from "@/lib/region";
import { relevance, usePrefs } from "@/lib/relevance";
import { supabase } from "@/lib/supabase";
import { rememberHere, useCard } from "@/lib/card";
import { ITEM_COLUMNS, type Item } from "@/lib/types";
import DetailDrawer from "./DetailDrawer";
import Icon, { StarSticker } from "./Icon";
import { BTN_LINE, Band, CalendarTabs, Chip, EmptyBox, ErrorBox, Poster, Skeleton, isFree, mdw, statusOf } from "./ui";

const DAYS = ["월", "화", "수", "목", "금", "토", "일"];
const SHOW = 6; // 하루에 먼저 보이는 건수
const LONG_DAYS = 30; // 이보다 길게 이어지는 행사는 '장기 행사'로 본다
const FILTER = "inline-flex h-11 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-control px-3 text-[16px] font-bold";
const spanDays = (it: Item) =>
  it.start_date && it.end_date ? Math.round((Date.parse(it.end_date) - Date.parse(it.start_date)) / 86400000) + 1 : 1;

/** 그날 열리는 행사. 그날 시작하는 것이 앞, 그다음은 기간이 짧은 것. (몇 해씩 이어지는 상설 행사가 위를 덮지 않게) */
function onDay(items: Item[], day: string): Item[] {
  const span = (it: Item) => Date.parse(it.end_date ?? it.start_date ?? day) - Date.parse(it.start_date ?? it.end_date ?? day);
  return items
    .filter((it) => (it.start_date ?? it.end_date ?? "") <= day && (it.end_date ?? it.start_date ?? "") >= day && opensWithin(it, day, day))
    .sort((a, b) => Number(b.start_date === day) - Number(a.start_date === day) || span(a) - span(b) || a.title.localeCompare(b.title));
}

function DayCard({ item, day, today, onOpen }: { item: Item; day: string; today: string; onOpen: (i: Item) => void }) {
  // 칸의 날짜가 아니라 행사를 기준으로 적는다 (지난 요일 칸의 장기 행사를 '종료'로 적지 않는다).
  const last = item.end_date ?? item.start_date ?? day;
  const status =
    last < today
      ? "끝난 행사"
      : day < today
        ? "지금도 진행 중"
        : day === today
          ? (statusOf(item, today)?.label ?? "진행 중")
          : item.start_date === day
            ? "이날 시작"
            : last === day
              ? "이날 마지막"
              : "기간 중";
  const time = shownTime(item.time_text)?.split("\n")[0];
  return (
    <button
      type="button"
      onClick={() => onOpen(item)}
      className={`flex w-full gap-3 rounded-[14px] bg-surface p-2.5 text-left lg:flex-col lg:gap-2 ${
        item.verify_level === "unconfirmed" ? "outline-dashed outline-[1.5px] -outline-offset-1 outline-ink" : ""
      }`}
    >
      <Poster item={item} past={last < today} className="h-[72px] w-[72px] lg:h-12 lg:w-full" />
      <span className="min-w-0 flex-1">
        <span className="flex flex-wrap gap-x-1.5 text-[14px] font-bold text-blue-text">
          {/* 시간과 상태가 한 줄에 안 들어가면 상태가 다음 줄로 내려간다. 시간은 제 줄을 넘칠 때만 말줄임 (전체는 상세에서) */}
          {time && (
            <span className="max-w-full truncate" title={time}>
              {time}
            </span>
          )}
          <span className={`shrink-0 ${time ? "font-normal text-sub" : ""}`}>{status}</span>
        </span>
        <span className="line-clamp-2 text-[16px] font-bold leading-[1.3] tracking-[-0.3px]">{item.title}</span>
        <span className="line-clamp-1 text-[14px] text-meta">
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
  const [loaded, setLoaded] = useState<{ key: string; rows: Item[] } | null>(null);
  const [failed, setFailed] = useState(false);
  const [saved, setSaved] = useState<Set<string>>(new Set());
  const [savedItems, setSavedItems] = useState<Item[]>([]); // 찜한 행사는 지역과 상관없이 보인다
  const prefs = usePrefs();
  const [savedOnly, setSavedOnly] = useState(false);
  const [mineOnly, setMineOnly] = useState(false);
  const [freeOnly, setFreeOnly] = useState(false);
  // 처음부터 켜 둔다: 몇 달씩 이어지는 전시가 매일 칸을 채워 하루 수백 건이 되기 때문 (2026-12-05 베타테스트).
  const [noLong, setNoLong] = useState(true);
  const [field, setField] = useState("");
  const [more, setMore] = useState<Set<string>>(new Set());
  const [open, setOpen] = useCard();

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
      setLoaded({ key: `${regionKey}|${monday}`, rows: (data as unknown as Item[]) ?? [] });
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
      .select(`item:item_id(${ITEM_COLUMNS})`)
      .then(({ data }) => {
        if (!alive) return;
        const rows = ((data ?? []) as unknown as { item: Item | null }[]).flatMap((r) => (r.item && r.item.category !== "benefit" ? [r.item] : []));
        setSavedItems(rows);
        setSaved(new Set(rows.map((r) => r.id)));
      });
    return () => {
      alive = false;
    };
  }, [user]);

  const KIND = { all: "공공·민간 전체", public: "공공만", private: "민간만" } as const;
  const on = Boolean(user) && savedOnly; // 로그아웃하면 '찜한 것만'은 풀린다
  // 지역이나 주를 바꾸는 동안에는 옛 목록을 보이지 않는다. 다른 출처가 올린 같은 행사는 하나로 합친다.
  const items = useMemo(
    () => (loaded?.key === `${regionKey}|${monday}` ? mergeSame(loaded.rows, saved) : null),
    [loaded, regionKey, monday, saved],
  );
  const base = useMemo(() => (on ? savedItems : (items ?? [])), [on, savedItems, items]);
  const fields = useMemo(() => [...new Set(base.flatMap((it) => it.interests ?? []))].sort(), [base]);
  const shown = useMemo(
    () =>
      base.filter(
        (it) =>
          (kind === "all" || (kind === "private") === isPrivate(it.category)) &&
          (!mineOnly || relevance(it, prefs).score > 0) &&
          (!freeOnly || isFree(it)) &&
          (!noLong || on || spanDays(it) <= LONG_DAYS) && // 찜한 것만 볼 때는 장기 행사도 그대로 보인다
          (!field || (it.interests ?? []).includes(field)),
      ),
    [base, kind, mineOnly, prefs, freeOnly, noLong, on, field],
  );
  // '장기 행사 제외'는 기본으로 켜져 있어 고른 조건으로 세지 않는다.
  const active = Number(on) + Number(mineOnly) + Number(freeOnly) + Number(Boolean(field)) + Number(kind !== "all");
  const clear = (everything = false) => {
    setSavedOnly(false);
    setMineOnly(false);
    setFreeOnly(false);
    if (everything) setNoLong(false);
    setField("");
    setKind("all");
  };
  const byDay = useMemo(() => new Map(week.map((d) => [d, onDay(shown, d)])), [week, shown]);
  const weekTotal = useMemo(() => new Set(week.flatMap((d) => (byDay.get(d) ?? []).map((it) => it.id))).size, [week, byDay]);
  const chip = (isOn: boolean) => `${FILTER} ${isOn ? "bg-ink text-white" : "bg-chip text-ink"}`;
  const filters = (
    <div className="border-b border-line bg-surface">
      <div className="no-bar more-right mx-auto flex max-w-[1200px] items-center gap-2 overflow-x-auto px-4 py-2.5 lg:flex-wrap lg:px-8" role="group" aria-label="보기 조건">
        {user ? (
          <button type="button" aria-pressed={on} onClick={() => setSavedOnly(!savedOnly)} className={chip(on)}>
            <Icon name="bookmark" size={18} fill={on} /> 찜한 것만
          </button>
        ) : (
          <Link href="/me" onClick={rememberHere} className={chip(false)} title="로그인하면 찜한 행사만 볼 수 있어요">
            <Icon name="bookmark" size={18} /> 찜한 것만 <span className="text-[13px] font-normal text-sub">로그인 필요</span>
          </Link>
        )}
        {user && (
          <button type="button" aria-pressed={mineOnly} onClick={() => setMineOnly(!mineOnly)} className={chip(mineOnly)} title="내 관심 스팟·관심 분야와 맞는 행사">
            <StarSticker size={18} /> 내 관심만
          </button>
        )}
        <button type="button" aria-pressed={noLong} onClick={() => setNoLong(!noLong)} className={chip(noLong)} title={`${LONG_DAYS}일 넘게 이어지는 행사를 빼요`}>
          장기 행사 제외
        </button>
        <button type="button" aria-pressed={freeOnly} onClick={() => setFreeOnly(!freeOnly)} className={chip(freeOnly)}>
          무료
        </button>
        <button
          type="button"
          aria-pressed={kind !== "all"}
          onClick={() => setKind(kind === "all" ? "public" : kind === "public" ? "private" : "all")}
          className={chip(kind !== "all")}
        >
          {KIND[kind]}
        </button>
        <select
          aria-label="분야"
          value={field}
          onChange={(e) => setField(e.target.value)}
          className={`${chip(Boolean(field))} cursor-pointer appearance-none pr-3`}
        >
          <option value="">분야 전체</option>
          {fields.map((f) => (
            <option key={f} value={f}>
              {f}
            </option>
          ))}
        </select>
        <span className="ml-auto shrink-0 whitespace-nowrap pl-2 text-[14px] text-meta">
          {offset === 0 ? "이번 주" : "이 주"} <b className="font-print text-[16px] text-ink">{weekTotal}</b>건
          {active > 0 && (
            <button type="button" onClick={() => clear()} className="ml-2 inline-flex h-11 items-center font-bold text-blue-text underline">
              조건 지우기
            </button>
          )}
        </span>
      </div>
    </div>
  );
  const nothing = items !== null && !failed && weekTotal === 0 && (
    <EmptyBox
      icon={on ? <Icon name="bookmark" /> : <Icon name="calendar" />}
      title={on ? "이 주에는 찜한 행사가 없어요" : "조건에 맞는 행사가 없어요"}
      action={
        active > 0 || noLong ? (
          <button type="button" onClick={() => clear(true)} className={BTN_LINE}>
            조건 지우고 모두 보기
          </button>
        ) : undefined
      }
    >
      {on ? "행사 상세에서 ‘찜’을 누르면 여기에 모여요. 다른 주로 넘겨 보거나 조건을 지워 보세요." : "조건을 줄이거나 다른 주로 넘겨 보세요."}
    </EmptyBox>
  );
  const stamped = (d: string) => (byDay.get(d) ?? []).some((it) => saved.has(it.id));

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
        <CalendarTabs on="week" />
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
                  aria-label={`${mdw(d)} ${count}건${stamped(d) ? ", 찜한 행사 있음" : ""}`}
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
                    // 좁은 칸에서 날짜 숫자를 가리지 않게, 오른쪽 위 모서리에 작은 책갈피로 찍는다.
                    <span
                      title="찜한 행사가 있는 날"
                      className="absolute -right-1 -top-1.5 grid h-6 w-6 -rotate-[10deg] place-items-center rounded-full bg-surface text-blue-text shadow-[inset_0_0_0_1.5px_var(--color-blue-text)]"
                    >
                      <Icon name="bookmark" size={14} fill />
                    </span>
                  )}
                </button>
              );
            })}
          </div>
          {filters}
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
            {nothing || dayList(day, 10)}
          </div>
        </div>

        {/* PC: 요일 7칸 */}
        <div className="hidden lg:block">{filters}</div>
        <div className="hidden overflow-x-auto px-8 py-6 lg:block">
          {nothing && <div className="mb-4 max-w-[480px]">{nothing}</div>}
          {failed && (
              <ErrorBox title="목록을 불러오지 못했어요" onRetry={() => window.location.reload()}>
                인터넷 연결을 확인하고 다시 시도해 주세요.
              </ErrorBox>
            )}
          {/* 폭 1024px 창에서도 일요일 칸까지 한 화면에 들어오게 한다 (옆으로 밀지 않아도 되게) */}
          <div className="grid min-w-[920px] grid-cols-[repeat(7,minmax(0,1fr))] gap-2.5 xl:gap-3">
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
