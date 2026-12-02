"use client";

import { useEffect, useState } from "react";
import { formatDay } from "@/lib/dates";
import { provinceLabel, useRegion } from "@/lib/region";
import { relevance, usePrefs } from "@/lib/relevance";
import { supabase } from "@/lib/supabase";
import { ITEM_COLUMNS, type Item } from "@/lib/types";
import ItemCard from "./ItemCard";
import ItemRow from "./ItemRow";

const PAGE = 30;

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
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [rows, setRows] = useState<Item[] | null>(null);
  const [total, setTotal] = useState(0);
  const [oldest, setOldest] = useState<string | null>(null);
  const [error, setError] = useState(false);
  const [open, setOpen] = useState<Item | null>(null);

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
  }, [mode, scopeKey, regionKey, search, page]);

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

  return (
    <div className="relative h-full overflow-hidden">
      <div className="h-full overflow-y-auto">
        <div className="mx-auto max-w-2xl px-4 py-6">
          <h1 className="text-xl font-bold">{mode === "benefits" ? "혜택" : "지난 행사"}</h1>
          <p className="mt-1 text-sm text-muted">
            {mode === "benefits"
              ? "지원금이나 감면처럼 특정 장소가 없는 혜택입니다. 신청 마감이 가까운 순으로 보입니다. 대상 요건은 원문 문장을 그대로 옮긴 것이며, 받을 수 있는지를 판정하지 않습니다."
              : `종료된 행사를 지우지 않고 보관합니다.${
                  oldest ? ` 공공 API에서 실제로 도달한 가장 오래된 행사는 ${formatDay(oldest, true)}에 시작한 것입니다.` : ""
                }`}
          </p>

          <div className="mt-4 flex flex-wrap items-center gap-2">
            {mode === "benefits" &&
              scopes.map((s) => (
                <button
                  key={s}
                  type="button"
                  aria-pressed={pick === s}
                  onClick={() => {
                    setPick(s);
                    setPage(0);
                  }}
                  className={`rounded-full border px-3 py-1.5 text-sm ${
                    pick === s
                      ? "border-ink bg-ink font-semibold text-white"
                      : "border-line bg-surface"
                  }`}
                >
                  {s === "local" ? view.label : provinceLabel(s)}
                </button>
              ))}
            <form
              className="ml-auto flex gap-1"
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
                className="w-40 rounded-md border border-line bg-surface px-3 py-1.5 text-sm"
              />
              <button type="submit" className="rounded-md border border-line bg-surface px-3 py-1.5 text-sm">
                찾기
              </button>
            </form>
          </div>

          <p className="mt-4 text-sm text-muted">
            {error
              ? "목록을 불러오지 못했습니다. 잠시 뒤 다시 열어 주세요."
              : rows === null
                ? "불러오는 중…"
                : `${total.toLocaleString()}건`}
          </p>

          <ul className="mt-2 space-y-2">
            {(rows ?? []).map((it) => (
              <ItemRow key={it.id} item={it} onOpen={setOpen} reasons={relevance(it, prefs).reasons} />
            ))}
          </ul>
          {rows?.length === 0 && !error && (
            <p className="mt-4 text-sm text-muted">조건에 맞는 항목이 없습니다.</p>
          )}

          {pages > 1 && (
            <div className="mt-5 flex items-center justify-center gap-3 text-sm">
              <button
                type="button"
                disabled={page === 0}
                onClick={() => setPage(page - 1)}
                className="rounded-md border border-line bg-surface px-3 py-1.5 disabled:opacity-40"
              >
                이전
              </button>
              <span>
                {page + 1} / {pages}
              </span>
              <button
                type="button"
                disabled={page + 1 >= pages}
                onClick={() => setPage(page + 1)}
                className="rounded-md border border-line bg-surface px-3 py-1.5 disabled:opacity-40"
              >
                다음
              </button>
            </div>
          )}
        </div>
      </div>

      {open && (
        <button
          type="button"
          aria-label="상세 카드 닫기"
          onClick={() => setOpen(null)}
          className="absolute inset-0 z-10 bg-ink/30"
        />
      )}
      <aside
        aria-label="상세 카드"
        aria-hidden={!open}
        className={`absolute inset-y-0 left-0 z-20 w-[min(100%,24rem)] border-r border-line bg-surface shadow-xl transition-transform duration-200 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        {open && <ItemCard item={open} onBack={() => setOpen(null)} />}
      </aside>
    </div>
  );
}
