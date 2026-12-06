"use client";

import { useEffect, useState } from "react";
import { formatDay } from "@/lib/dates";
import { provinceLabel, useRegion } from "@/lib/region";
import { relevance, usePrefs } from "@/lib/relevance";
import { supabase } from "@/lib/supabase";
import { useCard } from "@/lib/card";
import { ITEM_COLUMNS, type Item } from "@/lib/types";
import { isPrivate } from "@/lib/labels";
import DetailDrawer from "./DetailDrawer";
import { StarSticker } from "./Icon";
import ItemRow from "./ItemRow";
import Icon from "./Icon";
import { Band, CalendarTabs, Chip, EmptyBox, ErrorBox, Poster, Skeleton, mdw } from "./ui";

const PAGE = 30;
// 혜택의 분야: 원문(공공서비스 목록)이 붙인 분류 그대로.
const KINDS = ["생활안정", "고용·창업", "보건·의료", "보육·교육", "임신·출산", "보호·돌봄", "주거·자립", "문화·환경", "행정·안전", "농림축산어업"];

/** 혜택 탭과 지난 행사 메뉴가 함께 쓰는 목록 화면. 누르면 왼쪽에서 상세 카드가 나온다. */
export default function ItemBrowser({ mode }: { mode: "benefits" | "past" }) {
  const view = useRegion();
  const prefs = usePrefs();
  const regionKey = view.ids.join(",");
  // 혜택의 범위: 내 지역(시군구) → 그 지역이 속한 시·도 → 전국
  const provinces = [...new Set(view.ids.map((id) => id.split("-")[0]))];
  const scopes = ["local", ...provinces, "kr"];
  const [picked, setPick] = useState("local");
  const pick = scopes.includes(picked) ? picked : "local";
  const scopeKey = pick === "local" ? regionKey : pick;
  const [kind, setKind] = useState("");
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [rows, setRows] = useState<Item[] | null>(null);
  const [total, setTotal] = useState(0);
  const [oldest, setOldest] = useState<string | null>(null);
  const [error, setError] = useState(false);
  const [open, setOpen] = useCard();
  // 혜택: 내 관심 분야와 맞는 것을 목록 위에 따로 모아 보인다 (첫 쪽에서, 찾는 말이 없을 때).
  const [picks, setPicks] = useState<Item[]>([]);
  const fields = (prefs?.interests ?? []).join(",");
  useEffect(() => {
    let alive = true;
    (async () => {
      if (mode !== "benefits" || !fields || page !== 0 || search || kind) return alive && setPicks([]);
      const { data } = await supabase()
        .from("item")
        .select(ITEM_COLUMNS)
        .eq("category", "benefit")
        .in("region_id", scopeKey.split(","))
        .in("state", ["active", "changed"])
        .overlaps("interests", fields.split(","))
        .order("apply_end", { ascending: true, nullsFirst: false })
        .order("title")
        .limit(8);
      if (alive) setPicks((data as unknown as Item[]) ?? []);
    })();
    return () => {
      alive = false;
    };
  }, [mode, fields, page, search, kind, scopeKey]);

  useEffect(() => {
    let alive = true;
    (async () => {
      const db = supabase();
      let q = db.from("item").select(ITEM_COLUMNS, { count: "exact" });
      if (mode === "benefits") {
        q = q
          .eq("category", "benefit")
          .in("region_id", scopeKey.split(","))
          .in("state", ["active", "changed"])
          .order("apply_end", { ascending: true, nullsFirst: false })
          .order("title");
        if (kind) q = q.eq("subtype", kind);
      } else {
        q = q
          .in("region_id", regionKey.split(","))
          .neq("category", "benefit")
          .eq("state", "expired")
          .order("end_date", { ascending: false })
          .order("title");
      }
      if (search) q = q.ilike("title", `%${search.replace(/[%_]/g, "")}%`);
      const { data, count, error } = await q.range(page * PAGE, page * PAGE + PAGE - 1);
      if (!alive) return;
      setError(!!error);
      setRows((data as unknown as Item[]) ?? []);
      setTotal(count ?? 0);
    })();
    return () => {
      alive = false;
    };
  }, [mode, scopeKey, regionKey, search, kind, page]);

  useEffect(() => {
    if (mode !== "past") return;
    let alive = true;
    supabase()
      .from("item")
      .select("start_date")
      .in("region_id", regionKey.split(","))
      .eq("state", "expired")
      .neq("category", "benefit")
      .order("start_date")
      .limit(1)
      .then(({ data }) => alive && setOldest(data?.[0]?.start_date ?? null));
    return () => {
      alive = false;
    };
  }, [mode, regionKey]);

  const pages = Math.max(1, Math.ceil(total / PAGE));
  const countLine = error ? "목록을 불러오지 못했습니다. 잠시 뒤 다시 열어 주세요." : rows === null ? "불러오는 중…" : `${total.toLocaleString()}건`;

  // 지난 행사는 끝난 달별로 묶는다.
  const months: { key: string; items: Item[] }[] = [];
  if (mode === "past")
    for (const it of rows ?? []) {
      const key = (it.end_date ?? it.start_date ?? "").slice(0, 7);
      const last = months[months.length - 1];
      if (last?.key === key) last.items.push(it);
      else months.push({ key, items: [it] });
    }

  const finder = (
    <form
      className="flex gap-1.5"
      onSubmit={(e) => {
        e.preventDefault();
        setSearch(query.trim());
        setPage(0);
      }}
    >
      <input
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="이름으로 찾기"
        aria-label="이름으로 찾기"
        className="h-11 w-40 rounded-control border border-input-line bg-surface px-3 text-[16px]"
      />
      <button type="submit" className="h-11 rounded-control bg-surface px-3 text-[16px] font-bold shadow-[inset_0_0_0_1.5px_var(--color-ink)]">
        찾기
      </button>
      {search && (
        <button
          type="button"
          onClick={() => {
            setQuery("");
            setSearch("");
            setPage(0);
          }}
          className="h-11 whitespace-nowrap px-2 text-[15px] font-semibold underline"
        >
          지우기
        </button>
      )}
    </form>
  );

  return (
    <div className="relative h-full overflow-hidden">
      <div className="h-full overflow-y-auto">
        {mode === "benefits" ? (
          <>
            <Band kicker={`${view.label} · 공공 혜택`} title="동네 혜택">
              {finder}
            </Band>
            <div className="polka" />
          </>
        ) : (
          <>
            <CalendarTabs on="past" />
            <Band kicker={`${view.label} · 끝난 행사도 지우지 않고 보관`} title="지난 행사">
              {finder}
            </Band>
            <div className="hatch" />
          </>
        )}

        <div className="mx-auto max-w-[1200px] px-4 py-4 lg:px-8 lg:py-6">
          {/* 여기서 말하는 '혜택'이 무엇인지 먼저 밝힌다 (2026-12-06 3차 베타테스트: 할인·쿠폰인지 공공 혜택인지 헷갈린다는 의견) */}
          {mode === "benefits" && (
            <p className="mb-3 flex gap-2 rounded-control bg-surface px-3.5 py-3 text-[15px] leading-[1.6] text-meta">
              <Icon name="info" size={20} className="mt-0.5 shrink-0 text-blue" />
              <span>
                여기의 혜택은 <b className="text-ink">정부·지자체가 주는 지원금·감면·돌봄 같은 공공 서비스</b>예요(출처: 대한민국 공공서비스 정보). 가게
                할인·쿠폰이나 행사 사은품은 싣지 않아요. 행사의 참가비·무료 여부는 행사 카드에서 볼 수 있어요.
              </span>
            </p>
          )}
          {mode === "benefits" && (
            <div className="no-bar mb-3 flex items-center gap-2 overflow-x-auto pb-1" role="group" aria-label="범위">
              {scopes.map((s) => (
                <Chip
                  key={s}
                  on={pick === s}
                  onClick={() => {
                    setPick(s);
                    setPage(0);
                  }}
                >
                  {s === "local" ? view.label : provinceLabel(s)}
                </Chip>
              ))}
            </div>
          )}
          {mode === "benefits" && (
            <div className="no-bar more-right mb-3 flex items-center gap-2 overflow-x-auto pb-1" role="group" aria-label="분야">
              {["", ...KINDS].map((k) => (
                <Chip
                  key={k}
                  on={kind === k}
                  onClick={() => {
                    setKind(k);
                    setPage(0);
                  }}
                >
                  {k || "모든 분야"}
                </Chip>
              ))}
            </div>
          )}
          <p className="text-[14px] text-meta">
            {countLine}
            {mode === "benefits"
              ? " · 신청 마감이 가까운 순. 대상 요건은 원문 문장을 그대로 옮긴 것이며, 받을 수 있는지를 판정하지 않습니다."
              : oldest
                ? ` · 가장 오래된 기록은 ${formatDay(oldest, true)}에 시작한 행사`
                : ""}
          </p>

          {picks.length > 0 && (
            <section className="mt-4 rounded-card p-3 shadow-[inset_0_0_0_1.5px_var(--color-ink)]">
              <h2 className="flex items-center gap-1.5 text-[17px] font-bold">
                <StarSticker size={22} className="rotate-[8deg]" /> 내 관심 분야와 맞는 혜택
              </h2>
              <ul className="mt-3 grid gap-3 lg:grid-cols-2">
                {picks.map((it) => (
                  <ItemRow key={it.id} item={it} onOpen={setOpen} reasons={relevance(it, prefs).reasons} />
                ))}
              </ul>
              <p className="mt-2 text-[14px] text-meta">
                고르신 관심 분야로 먼저 모은 것입니다. 받을 수 있는지를 판정한 것이 아닙니다. 전체 목록은 아래에 이어집니다.
              </p>
            </section>
          )}

          {mode === "benefits" ? (
            <ul className="mt-4 grid gap-4 lg:grid-cols-2">
              {(rows ?? []).map((it) => (
                <ItemRow key={it.id} item={it} onOpen={setOpen} reasons={relevance(it, prefs).reasons} />
              ))}
            </ul>
          ) : (
            months.map((m) => (
              <section key={m.key} className="mt-5">
                <h2 className="flex items-baseline gap-2">
                  <span className="font-print text-[22px] font-extrabold">{m.key ? `${Number(m.key.slice(5))}월` : "날짜 없음"}</span>
                  <span className="text-[14px] text-meta">
                    {m.key.slice(0, 4)}년 · 이 페이지에 {m.items.length}건
                  </span>
                </h2>
                <ul className="mt-2 grid gap-2 lg:grid-cols-3">
                  {m.items.map((it) => (
                    <li key={it.id} className="min-w-0">
                      <button type="button" onClick={() => setOpen(it)} className="flex w-full items-center gap-3 rounded-card bg-surface p-2.5 text-left">
                        <span className="relative shrink-0">
                          <Poster item={it} past className="h-14 w-14" />
                          <span className="absolute -bottom-1 -right-1 -rotate-[8deg] rounded-poster bg-surface px-1 text-[13px] font-bold shadow-[inset_0_0_0_1.5px_var(--color-ink)]">
                            종료
                          </span>
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="line-clamp-2 text-[16px] font-bold leading-[1.3]">{it.title}</span>
                          <span className="block truncate text-[14px] text-meta">
                            {mdw(it.end_date ?? it.start_date)} · {it.place_text ?? "장소 확인되지 않음"} · {isPrivate(it.category) ? "민간" : "공공"}
                          </span>
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            ))
          )}
          {rows === null && !error && (
            <div className="mt-4">
              <Skeleton />
            </div>
          )}
          {error && (
            <div className="mt-4">
              <ErrorBox title="목록을 불러오지 못했어요" onRetry={() => window.location.reload()}>
                인터넷 연결을 확인하고 다시 시도해 주세요.
              </ErrorBox>
            </div>
          )}
          {rows?.length === 0 && !error && (
            <div className="mt-4">
              {search ? (
                <EmptyBox icon={<Icon name="info" />} title={`‘${search}’(으)로 찾은 것이 없어요`}>
                  {mode === "benefits" ? "다른 범위(우리 구·서울시·전국)에는 있을 수 있어요. 위에서 범위를 바꿔 보세요." : "낱말을 줄이거나 바꿔서 다시 찾아 보세요."}
                </EmptyBox>
              ) : mode === "benefits" ? (
                <EmptyBox icon={<Icon name="info" />} title={kind ? `이 범위에는 ‘${kind}’ 혜택이 없어요` : "이 범위에는 등록된 혜택이 없어요"}>
                  위에서 범위(서울시·전국){kind ? "나 분야" : ""}를 바꿔 보세요.
                </EmptyBox>
              ) : (
                <EmptyBox icon={<Icon name="info" />} title="아직 지난 행사가 없어요">
                  이 지역은 행사를 모으기 시작한 지 얼마 안 됐어요. 지난 행사는 날이 지나면서 쌓입니다.
                </EmptyBox>
              )}
            </div>
          )}

          {pages > 1 && (
            <div className="mt-6 flex items-center justify-center gap-3 text-[16px] font-bold">
              <button
                type="button"
                disabled={page === 0}
                onClick={() => setPage(page - 1)}
                className="h-11 rounded-control bg-surface px-4 shadow-[inset_0_0_0_1.5px_var(--color-ink)] disabled:opacity-40"
              >
                이전
              </button>
              <span className="font-print">
                {page + 1} / {pages}
              </span>
              <button
                type="button"
                disabled={page + 1 >= pages}
                onClick={() => setPage(page + 1)}
                className="h-11 rounded-control bg-surface px-4 shadow-[inset_0_0_0_1.5px_var(--color-ink)] disabled:opacity-40"
              >
                다음
              </button>
            </div>
          )}
        </div>
      </div>
      <DetailDrawer item={open} onClose={() => setOpen(null)} />
    </div>
  );
}
