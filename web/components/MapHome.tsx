"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { type Period, formatDay, periodRange, todayKST } from "@/lib/dates";
import { isPrivate } from "@/lib/labels";
import { useRegion } from "@/lib/region";
import { atSpot, relevance, usePrefs } from "@/lib/relevance";
import { supabase } from "@/lib/supabase";
import { ITEM_COLUMNS, type Item } from "@/lib/types";
import ItemCard from "./ItemCard";
import ItemRow from "./ItemRow";
import KakaoMap, { type Pin, type PinGroup, type Star } from "./KakaoMap";

const PERIODS: { key: Period; label: string }[] = [
  { key: "today", label: "오늘" },
  { key: "week", label: "이번 주" },
  { key: "weekend", label: "주말" },
  { key: "pick", label: "날짜 선택" },
];
const KINDS = [
  { key: "all", label: "전체" },
  { key: "public", label: "공공" },
  { key: "private", label: "민간" },
] as const;
type Kind = (typeof KINDS)[number]["key"];

// 같은 건물이 다른 이름으로 등록된 경우가 많아, 약 10m 안의 장소는 아이콘 하나로 묶는다.
const spotKey = (it: Item) =>
  it.place ? `${it.place.lat.toFixed(4)},${it.place.lng.toFixed(4)}` : null;

type Panel =
  | { kind: "all" }
  | { kind: "noplace" }
  | ({ kind: "spots" } & PinGroup)
  | { kind: "mine"; id: string; name: string };
const NONE: string[] = [];

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={`rounded-full border px-3 py-1.5 text-sm shadow-sm ${
        on ? "border-ink bg-ink font-semibold text-white" : "border-line bg-surface text-ink"
      }`}
    >
      {children}
    </button>
  );
}

/** 지도(홈): 지도 위 아이콘 → 왼쪽 목록 패널 → 상세 카드. */
export default function MapHome() {
  const [items, setItems] = useState<Item[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [period, setPeriod] = useState<Period>("week");
  const [picked, setPicked] = useState(todayKST());
  const [kind, setKind] = useState<Kind>("all");
  const [panel, setPanel] = useState<Panel | null>(null);
  const [open, setOpen] = useState<Item | null>(null);
  const view = useRegion();
  const prefs = usePrefs();
  const regionKey = view.ids.join(",");
  const statuses = view.ids.map(view.status);
  const partial = statuses.includes("waiting")
    ? " · 행사 정보는 준비 중 (혜택만 제공)"
    : statuses.includes("building")
      ? " · 공공기관 등록 정보만 (탐색 준비 중)"
      : "";

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        // 만료되지 않은 행사만. 혜택은 혜택 탭에서 본다.
        const { data, error } = await supabase()
          .from("item")
          .select(`${ITEM_COLUMNS},place:place_id(id,name,lat,lng)`)
          .in("region_id", regionKey.split(","))
          .neq("category", "benefit")
          .in("state", ["active", "changed", "cancelled"])
          .order("start_date")
          .limit(1000);
        if (error) throw error;
        if (alive) {
          setItems((data as unknown as Item[]) ?? []);
          setPanel(null);
          setOpen(null);
        }
      } catch {
        if (alive) setError("항목을 불러오지 못했습니다. 잠시 뒤 다시 열어 주세요.");
      }
    })();
    return () => {
      alive = false;
    };
  }, [regionKey]);

  // 내가 고른 관심 장소의 좌표 (지도에 별로 보인다). 장소 사전에 그 spot 으로 이어진 장소가 있을 때만.
  const [stars, setStars] = useState<Star[]>([]);
  const spotKeys = (prefs?.spots ?? []).map((s) => s.id).join(",");
  useEffect(() => {
    let alive = true;
    (async () => {
      if (!spotKeys) return alive && setStars([]);
      const { data } = await supabase().from("place").select("spot_id,name,lat,lng").in("spot_id", spotKeys.split(","));
      const rows = (data ?? []) as { spot_id: string; name: string; lat: number; lng: number }[];
      if (alive) setStars(rows.map((r) => ({ id: r.spot_id, name: r.name, lat: r.lat, lng: r.lng })));
    })();
    return () => {
      alive = false;
    };
  }, [spotKeys]);

  // 보일 행사가 없는 지역(경기·인천 등)에서는 그 지역의 문화시설 좌표로 지도를 옮긴다.
  const [fallback, setFallback] = useState<{ lat: number; lng: number }[]>([]);
  const empty = items !== null && !items.some((it) => it.place);
  useEffect(() => {
    let alive = true;
    (async () => {
      if (!empty) return alive && setFallback([]);
      const { data } = await supabase().from("place").select("lat,lng").in("region_id", regionKey.split(",")).limit(80);
      if (alive) setFallback((data as { lat: number; lng: number }[]) ?? []);
    })();
    return () => {
      alive = false;
    };
  }, [empty, regionKey]);

  const [from, to] = periodRange(period, picked);

  const shown = useMemo(() => {
    return (items ?? []).filter((it) => {
      if (kind === "public" && isPrivate(it.category)) return false;
      if (kind === "private" && !isPrivate(it.category)) return false;
      const s = it.start_date ?? it.end_date;
      const e = it.end_date ?? it.start_date;
      return !!s && !!e && s <= to && e >= from;
    });
  }, [items, kind, from, to]);

  const pins = useMemo<Pin[]>(() => {
    const by = new Map<string, Pin>();
    for (const it of shown) {
      const key = spotKey(it);
      if (!it.place || !key) continue;
      const p = by.get(key) ?? {
        key,
        name: it.place.name,
        lat: it.place.lat,
        lng: it.place.lng,
        count: 0,
        allPrivate: true,
        allUnconfirmed: true,
        unconfirmed: 0,
      };
      p.count += 1;
      p.allPrivate &&= isPrivate(it.category);
      p.allUnconfirmed &&= it.verify_level === "unconfirmed";
      p.unconfirmed += it.verify_level === "unconfirmed" ? 1 : 0;
      by.set(key, p);
    }
    return [...by.values()];
  }, [shown]);

  const noPlace = useMemo(() => shown.filter((it) => !it.place), [shown]);

  const listed = useMemo(() => {
    if (!panel) return [];
    const rows =
      panel.kind === "all"
        ? shown
        : panel.kind === "noplace"
          ? noPlace
          : panel.kind === "mine"
            ? shown.filter((it) => atSpot(it, panel))
            : shown.filter((it) => panel.keys.includes(spotKey(it) ?? ""));
    const today = todayKST();
    // 나와 관련된 것 먼저 → 진행 중 → 예정 순
    const score = new Map(rows.map((it) => [it.id, relevance(it, prefs).score]));
    return [...rows].sort((a, b) => {
      const ag = (a.start_date ?? "") <= today ? 0 : 1;
      const bg = (b.start_date ?? "") <= today ? 0 : 1;
      return (
        (score.get(b.id) ?? 0) - (score.get(a.id) ?? 0) ||
        ag - bg ||
        (a.start_date ?? "").localeCompare(b.start_date ?? "")
      );
    });
  }, [panel, shown, noPlace, prefs]);

  const panelTitle = !panel
    ? ""
    : panel.kind === "all"
      ? "전체 목록"
      : panel.kind === "noplace"
        ? "지도에 없는 항목"
        : panel.kind === "mine"
          ? `★ ${panel.name}`
          : panel.name;

  const selectPlace = useCallback((group: PinGroup) => {
    setOpen(null);
    setPanel({ kind: "spots", ...group });
  }, []);

  const selectStar = useCallback((star: Star) => {
    setOpen(null);
    setPanel({ kind: "mine", id: star.id, name: star.name });
  }, []);

  const closePanel = () => {
    setPanel(null);
    setOpen(null);
  };

  const rangeLabel = from === to ? formatDay(from) : `${formatDay(from)} ~ ${formatDay(to)}`;

  return (
    <div className="relative h-full overflow-hidden">
      <KakaoMap
        pins={pins}
        selected={panel?.kind === "spots" ? panel.keys : NONE}
        onSelect={selectPlace}
        stars={stars}
        onStar={selectStar}
        fitKey={regionKey}
        fallback={fallback}
      />

      {/* 시기·구분 단추 */}
      <div className="pointer-events-none absolute inset-x-0 top-0 z-10 flex flex-col gap-2 p-3">
        <div className="pointer-events-auto flex flex-wrap items-center gap-1.5" role="group" aria-label="시기">
          {PERIODS.map((p) => (
            <Chip key={p.key} on={period === p.key} onClick={() => setPeriod(p.key)}>
              {p.label}
            </Chip>
          ))}
          {period === "pick" && (
            <input
              type="date"
              value={picked}
              min={todayKST()}
              onChange={(e) => setPicked(e.target.value)}
              aria-label="날짜"
              className="rounded-full border border-line bg-surface px-3 py-1 text-sm shadow-sm"
            />
          )}
        </div>
        <div className="pointer-events-auto flex flex-wrap items-center gap-1.5" role="group" aria-label="구분">
          {KINDS.map((k) => (
            <Chip key={k.key} on={kind === k.key} onClick={() => setKind(k.key)}>
              {k.label}
            </Chip>
          ))}
        </div>
      </div>

      {/* 확인 수준 범례: 항상 보인다 */}
      <div className="absolute bottom-16 right-3 z-10 rounded-lg border border-line bg-surface/95 px-3 py-2 text-xs shadow-sm sm:bottom-3">
        <ul className="space-y-1.5">
          <li className="flex items-center gap-2">
            <span className="inline-block h-3.5 w-3.5 rounded-full bg-public" /> 공공
          </li>
          <li className="flex items-center gap-2">
            <span className="inline-block h-3.5 w-3.5 rounded-[3px] bg-private" /> 민간
          </li>
          <li className="flex items-center gap-2">
            <span className="inline-block h-3.5 w-3.5 rounded-full border-2 border-dashed border-ink" />
            공지 확인불가 (점선)
          </li>
        </ul>
      </div>

      {/* 아래 요약 줄 */}
      <div className="absolute inset-x-0 bottom-0 z-10 flex items-center gap-2 border-t border-line bg-surface/95 px-3 py-2 text-sm sm:inset-x-auto sm:bottom-3 sm:left-3 sm:rounded-lg sm:border">
        <span className="min-w-0 flex-1 truncate">
          {error
            ? error
            : items === null
              ? "불러오는 중…"
              : `${rangeLabel} · ${shown.length}건${partial}`}
        </span>
        <button
          type="button"
          onClick={() => {
            setOpen(null);
            setPanel({ kind: "all" });
          }}
          className="shrink-0 rounded-md bg-ink px-3 py-1.5 font-semibold text-white"
        >
          목록으로 보기
        </button>
        {noPlace.length > 0 && (
          <button
            type="button"
            onClick={() => {
              setOpen(null);
              setPanel({ kind: "noplace" });
            }}
            className="shrink-0 rounded-md border border-line bg-surface px-3 py-1.5"
          >
            지도에 없는 항목 {noPlace.length}
          </button>
        )}
      </div>

      {/* 목록 패널: 휴대전화에서도 왼쪽에서 밀려 나온다 */}
      <aside
        aria-label="이벤트 목록"
        aria-hidden={!panel}
        className={`absolute inset-y-0 left-0 z-20 flex w-[min(100%,24rem)] flex-col border-r border-line bg-surface shadow-xl transition-transform duration-200 ${
          panel ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        {panel &&
          (open ? (
            <ItemCard item={open} onBack={() => setOpen(null)} />
          ) : (
            <>
              <div className="flex items-start gap-2 border-b border-line px-4 py-3">
                <div className="min-w-0 flex-1">
                  <h2 className="font-bold leading-snug">{panelTitle}</h2>
                  <p className="text-sm text-muted">
                    {rangeLabel} · {listed.length}건
                  </p>
                </div>
                <button
                  type="button"
                  onClick={closePanel}
                  aria-label="목록 닫기"
                  className="rounded-md px-2 py-1 text-lg leading-none text-muted hover:bg-paper"
                >
                  ×
                </button>
              </div>
              <div className="min-h-0 flex-1 overflow-y-auto p-3">
                {listed.length ? (
                  <ul className="space-y-2">
                    {listed.map((it) => (
                      <ItemRow key={it.id} item={it} onOpen={setOpen} reasons={relevance(it, prefs).reasons} />
                    ))}
                  </ul>
                ) : (
                  <p className="p-3 text-sm text-muted">
                    {panel.kind === "mine"
                      ? "이 기간에는 이 관심 장소의 소식이 없습니다. 시기를 바꿔 보세요."
                      : "이 기간에는 조건에 맞는 소식이 없습니다. 시기나 구분을 바꿔 보세요."}
                  </p>
                )}
                {panel.kind === "noplace" && (
                  <p className="mt-3 px-1 text-xs text-muted">
                    장소 사전에 좌표가 없는 장소의 항목입니다. 지도에는 표시하지 않고 목록으로만
                    보여 드립니다.
                  </p>
                )}
              </div>
            </>
          ))}
      </aside>
    </div>
  );
}
