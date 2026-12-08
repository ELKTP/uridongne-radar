"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { type Period, formatDay, opensWithin, periodRange, todayKST } from "@/lib/dates";
import { isPrivate } from "@/lib/labels";
import { mergeSame } from "@/lib/merge";
import { REGION_OPEN, setRegion, useRegion } from "@/lib/region";
import { atSpot, relevance, usePrefs } from "@/lib/relevance";
import { supabase } from "@/lib/supabase";
import { useCard } from "@/lib/card";
import { ITEM_COLUMNS, type Item } from "@/lib/types";
import Icon, { StarSticker } from "./Icon";
import ItemCard from "./ItemCard";
import ItemRow from "./ItemRow";
import { Chip, EmptyBox, ErrorBox, Poster, Skeleton, isFree, md, statusOf } from "./ui";
import KakaoMap, { type Pin, type PinGroup, type Star } from "./KakaoMap";

const PERIODS: { key: Period; label: string }[] = [
  { key: "today", label: "오늘" },
  { key: "week", label: "이번 주" },
  { key: "weekend", label: "주말" },
  { key: "pick", label: "날짜 선택" },
];
const KINDS = [
  { key: "all", label: "공공·민간 전체" },
  { key: "public", label: "공공만" },
  { key: "private", label: "민간만" },
] as const;
type Kind = (typeof KINDS)[number]["key"];

// 지도 표시는 건물·공원 단위(관심 스팟)로 묶는다. 스팟에 속하지 않은 장소는 약 10m 안의 것끼리 아이콘 하나로 묶는다.
const spotKey = (it: Item) =>
  !it.place ? null : it.spot_id ? `s:${it.spot_id}` : `${it.place.lat.toFixed(4)},${it.place.lng.toFixed(4)}`;

type Panel =
  | { kind: "all" }
  | { kind: "noplace" }
  | ({ kind: "spots" } & PinGroup)
  | { kind: "mine"; id: string; name: string };
const NONE: string[] = [];

// 고른 지역의 행사가 이보다 적으면 가까운 지역의 행사도 함께 보인다 (경기·인천은 공공 자료가 적다. 2026-12-07).
const FEW = 10;
const NEAR_LAT = 0.09; // 위도 약 10km
const NEAR_LNG = 0.11; // 경도 약 10km
const NEAR_MAX = 80;
const middle = (xs: number[]) => [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)];

/** 지역의 장소 좌표 한가운데에서 가까운, 다른 지역의 행사. 가까운 순. 좌표를 모르면 빈 목록. */
async function nearbyItems(regionIds: string[], own: Item[]): Promise<{ rows: Item[]; km: number }> {
  let spots = own.flatMap((it) => (it.place ? [{ lat: it.place.lat, lng: it.place.lng }] : []));
  if (spots.length < 3) {
    const { data } = await supabase().from("place").select("lat,lng").in("region_id", regionIds).limit(80);
    spots = (data as { lat: number; lng: number }[]) ?? [];
  }
  if (!spots.length) return { rows: [], km: 0 };
  const lat = middle(spots.map((p) => p.lat));
  const lng = middle(spots.map((p) => p.lng));
  const far = (it: Item) => (it.place ? (it.place.lat - lat) ** 2 + ((it.place.lng - lng) * 0.8) ** 2 : 9);
  // 10km 안에 거의 없으면(외곽 군 지역) 25km 까지 넓혀 한 번 더 찾는다.
  for (const wide of [1, 2.5]) {
    const { data, error } = await supabase()
      .from("item")
      .select(`${ITEM_COLUMNS},place:place_id!inner(id,name,lat,lng),spot:spot_id(name)`)
      .not("region_id", "in", `(${regionIds.join(",")})`)
      .neq("category", "benefit")
      .in("state", ["active", "changed", "cancelled"])
      .gte("place.lat", lat - NEAR_LAT * wide)
      .lte("place.lat", lat + NEAR_LAT * wide)
      .gte("place.lng", lng - NEAR_LNG * wide)
      .lte("place.lng", lng + NEAR_LNG * wide)
      .limit(500);
    if (error) break;
    const rows = mergeSame((data as unknown as Item[]) ?? [])
      .sort((a, b) => far(a) - far(b))
      .slice(0, NEAR_MAX);
    if (rows.length >= FEW || wide > 1) return { rows, km: 10 * wide };
  }
  return { rows: [], km: 0 };
}

const ALL: Panel = { kind: "all" };

/** 화면이 조건에 맞는가 (처음 그릴 때는 아니라고 본다). */
function useMedia(query: string) {
  const [hit, setHit] = useState(false);
  useEffect(() => {
    const q = window.matchMedia(query);
    const on = () => setHit(q.matches);
    on();
    q.addEventListener("change", on);
    return () => q.removeEventListener("change", on);
  }, [query]);
  return hit;
}
/** PC 폭인가. 목록과 상세를 한 곳에만 그리려고 쓴다. */
const useDesktop = () => useMedia("(min-width: 1024px)");
// 화면 세로가 이보다 짧으면(접는 전화기의 펼친 화면, 앱 안 브라우저) 지도 아래의 카드 줄을 접어 둔다.
// 지도가 이 화면의 중심이라 지도 칸부터 지킨다 (2026-12-06 사용자 의견).
const TALL = "(min-height: 760px)";

/** 지도(홈): 지도 위 아이콘 → 왼쪽 목록 패널 → 상세 카드. */
export default function MapHome() {
  // 받아 온 행사와 그 지역. 지역을 바꾸면 새 자료가 올 때까지 옛 목록을 쓰지 않는다.
  const [loaded, setLoaded] = useState<{ key: string; rows: Item[]; near: Set<string>; km: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [period, setPeriod] = useState<Period>("week");
  const [picked, setPicked] = useState(todayKST());
  const [kind, setKind] = useState<Kind>("all");
  const [free, setFree] = useState(false);
  const desktop = useDesktop();
  const tall = useMedia(TALL);
  const [strip, setStrip] = useState<boolean | null>(null); // 카드 줄을 사용자가 직접 펴거나 접었는가
  const stripOpen = strip ?? tall;
  const [panel, setPanel] = useState<Panel | null>(null);
  const [open, setOpen] = useCard();
  const firstLoad = useRef(true);
  const view = useRegion();
  const prefs = usePrefs();
  const regionKey = view.ids.join(",");
  const items = loaded?.key === regionKey ? loaded.rows : null;
  const near = loaded?.key === regionKey ? loaded.near : null; // 가까운 다른 지역에서 가져온 행사
  const statuses = view.ids.map(view.status);
  // 직접 찾아보는 탐색을 아직 하지 않는 지역: 공공 자료(공공 API)로 받은 것만 있다. 그 자료에는 민간 공연장의 행사도 들어 있다.
  const partial = statuses.some((s) => s === "waiting" || s === "building") ? " · 이 지역은 공공 자료로 받은 행사만 있어요" : "";

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        // 만료되지 않은 행사만. 혜택은 혜택 탭에서 본다.
        const { data, error } = await supabase()
          .from("item")
          .select(`${ITEM_COLUMNS},place:place_id(id,name,lat,lng),spot:spot_id(name)`)
          .in("region_id", regionKey.split(","))
          .neq("category", "benefit")
          .in("state", ["active", "changed", "cancelled"])
          .order("start_date")
          .limit(1000);
        if (error) throw error;
        const own = mergeSame((data as unknown as Item[]) ?? []);
        // 이 지역의 행사가 적으면 가까운 지역의 행사를 뒤에 붙인다 (못 받아도 이 지역 것은 그대로 보인다).
        const none = { rows: [] as Item[], km: 0 };
        const extra = own.length < FEW ? await nearbyItems(regionKey.split(","), own).catch(() => none) : none;
        if (alive) {
          setLoaded({ key: regionKey, rows: [...own, ...extra.rows], near: new Set(extra.rows.map((it) => it.id)), km: extra.km });
          setPanel(null);
          if (!firstLoad.current) setOpen(null); // 주소로 바로 연 카드는 첫 불러오기에서 닫지 않는다
          firstLoad.current = false;
        }
      } catch {
        if (alive) setError("항목을 불러오지 못했습니다. 잠시 뒤 다시 열어 주세요.");
      }
    })();
    return () => {
      alive = false;
    };
  }, [regionKey, setOpen]);

  // 내가 고른 관심 스팟의 좌표 (지도에 별로 보인다). 장소 사전에 그 spot 으로 이어진 장소가 있을 때만.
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
  const [facilities, setFallback] = useState<{ lat: number; lng: number }[]>([]);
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

  // 고른 시기에 핀이 하나도 없으면, 이 지역의 다른 시기 행사 장소(없으면 문화시설)로 지도를 맞춘다.
  const fallback = useMemo(() => {
    const places = (items ?? []).flatMap((it) => (it.place ? [{ lat: it.place.lat, lng: it.place.lng }] : []));
    return places.length ? places : facilities;
  }, [items, facilities]);

  const [from, to] = periodRange(period, picked);

  const shown = useMemo(() => {
    return (items ?? []).filter((it) => {
      if (kind === "public" && isPrivate(it.category)) return false;
      if (kind === "private" && !isPrivate(it.category)) return false;
      if (free && !isFree(it)) return false;
      const s = it.start_date ?? it.end_date;
      const e = it.end_date ?? it.start_date;
      return !!s && !!e && s <= to && e >= from && opensWithin(it, from, to); // 요일이 안 맞는 프로그램은 뺀다
    });
  }, [items, kind, free, from, to]);

  const pins = useMemo<Pin[]>(() => {
    const by = new Map<string, Pin>();
    for (const it of shown) {
      const key = spotKey(it);
      if (!it.place || !key) continue;
      const p = by.get(key) ?? {
        key,
        name: it.spot?.name ?? it.place.name,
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

  // 휴대전화에서 행사 주소(?item=…)로 바로 들어오면 고른 목록이 없다. 그때도 카드가 보이게 전체 목록을 바탕으로 삼는다.
  const current = panel ?? (desktop || open ? ALL : null);
  const listed = useMemo(() => {
    const panel = current;
    if (!panel) return [];
    const rows =
      panel.kind === "all"
        ? shown
        : panel.kind === "noplace"
          ? noPlace
          : panel.kind === "mine"
            ? shown.filter((it) => atSpot(it, prefs?.spots.find((s) => s.id === panel.id) ?? panel))
            : shown.filter((it) => panel.keys.includes(spotKey(it) ?? ""));
    const today = todayKST();
    // 나와 관련된 것 먼저 → 진행 중 → 예정 순
    const score = new Map(rows.map((it) => [it.id, relevance(it, prefs).score]));
    return [...rows].sort((a, b) => {
      const an = near?.has(a.id) ? 1 : 0; // 고른 지역의 행사가 먼저
      const bn = near?.has(b.id) ? 1 : 0;
      if (an !== bn) return an - bn;
      const ag = (a.start_date ?? "") <= today ? 0 : 1;
      const bg = (b.start_date ?? "") <= today ? 0 : 1;
      return (
        (score.get(b.id) ?? 0) - (score.get(a.id) ?? 0) ||
        ag - bg ||
        (a.start_date ?? "").localeCompare(b.start_date ?? "")
      );
    });
  }, [current, shown, noPlace, prefs, near]);

  const panelTitle = !current
    ? ""
    : current.kind === "all"
      ? "전체 목록"
      : current.kind === "noplace"
        ? "위치를 모르는 행사"
        : current.name;

  // 지금 진행 중인 것 (모바일 지도 아래의 가로 줄)
  const nowOn = useMemo(() => shown.filter((it) => statusOf(it)?.tone === "now"), [shown]);
  const ongoing = useMemo(() => nowOn.slice(0, 10), [nowOn]);

  const selectPlace = useCallback((group: PinGroup) => {
    setOpen(null);
    setPanel({ kind: "spots", ...group });
  }, [setOpen]);

  const selectStar = useCallback((star: Star) => {
    setOpen(null);
    setPanel({ kind: "mine", id: star.id, name: star.name });
  }, [setOpen]);

  const closePanel = () => {
    setPanel(null);
    setOpen(null);
  };

  const rangeLabel = from === to ? formatDay(from) : `${formatDay(from)} ~ ${formatDay(to)}`;

  const count = error ? error : items === null ? "불러오는 중…" : `${rangeLabel} · ${shown.length}건${near?.size ? ` · 이 지역 행사가 적어 가까운 지역(약 ${loaded?.km}km 안)의 행사도 함께 보여요` : partial}`;

  const chips = (
    <div className="no-bar more-right flex items-center gap-2 overflow-x-auto pb-1 lg:flex-wrap lg:overflow-visible" role="group" aria-label="시기와 구분">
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
          className="h-11 shrink-0 rounded-control border border-input-line bg-surface px-2 text-[15px]"
        />
      )}
      <Chip on={kind !== "all"} onClick={() => setKind(KINDS[(KINDS.findIndex((k) => k.key === kind) + 1) % KINDS.length].key)}>
        {KINDS.find((k) => k.key === kind)?.label}
      </Chip>
      <Chip on={free} onClick={() => setFree(!free)}>
        무료
      </Chip>
      {(kind !== "all" || free) && (
        <button
          type="button"
          onClick={() => {
            setKind("all");
            setFree(false);
          }}
          className="h-11 shrink-0 whitespace-nowrap px-2 text-[15px] font-semibold text-blue-text underline"
        >
          조건 풀기
        </button>
      )}
    </div>
  );

  // 고른 장소(또는 전체)의 머리 띠 + 카드 목록
  const list = current && (
    <>
      <div className="flex items-center gap-3 rounded-card bg-blue px-4 py-3.5 text-white">
        <div className="min-w-0 flex-1">
          <p className="text-[13px] text-white/90">{rangeLabel}</p>
          <h2 className="flex items-center gap-1.5 font-print text-[24px] font-extrabold leading-[1.2]">
            {current.kind === "mine" ? <StarSticker size={26} className="shrink-0 rotate-[8deg]" /> : <Icon name="map" className="shrink-0" />}
            <span className="line-clamp-2 min-w-0 break-words" title={panelTitle}>{panelTitle}</span>
          </h2>
          <p className="mt-0.5 text-[15px]">행사 {listed.length}건</p>
        </div>
        {panel && (
          <button
            type="button"
            onClick={closePanel}
            aria-label="목록 닫기"
            className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-surface text-ink"
          >
            <Icon name="close" />
          </button>
        )}
      </div>
      {listed.length ? (
        <ul className="mt-3 space-y-3">
          {listed.map((it) => (
            <ItemRow key={it.id} item={it} onOpen={setOpen} reasons={relevance(it, prefs).reasons} selected={open?.id === it.id} />
          ))}
        </ul>
      ) : (
        <div className="mt-3">
          {error ? (
            <ErrorBox title="목록을 불러오지 못했어요" onRetry={() => window.location.reload()}>
              인터넷 연결을 확인하고 다시 시도해 주세요.
            </ErrorBox>
          ) : items === null ? (
            <Skeleton />
          ) : (
            <EmptyBox icon={current.kind === "mine" ? <StarSticker /> : <Icon name="map" />} title="이 기간에는 열리는 행사가 없어요">
              {current.kind === "mine"
                ? "이 관심 스팟의 소식이 없어요. 시기를 넓혀 보세요."
                : kind !== "all" || free
                  ? "고른 조건(구분·무료)에 맞는 행사가 없어요. 위의 ‘조건 풀기’를 눌러 보세요."
                  : "시기를 바꾸면 다가오는 행사를 볼 수 있어요."}
            </EmptyBox>
          )}
        </div>
      )}
      {current.kind === "noplace" && (
        <p className="mt-3 px-1 text-[14px] text-meta">
          받은 정보에 정확한 위치가 없는 행사예요. 지도에는 표시하지 않고 목록으로만 보여 드려요.
        </p>
      )}
    </>
  );

  // 휴대전화의 한 줄 띠에서는 짧게 적는다 (360px 에서도 한 줄에 들어가게).
  const extra = noPlace.length > 0 && (
    <button
      type="button"
      onClick={() => {
        setOpen(null);
        setPanel({ kind: "noplace" });
      }}
      aria-label={`위치를 모르는 행사 ${noPlace.length}건`}
      className="-my-2.5 shrink-0 whitespace-nowrap py-2.5 text-[14px] font-semibold text-blue-text underline"
    >
      {desktop ? "위치를 모르는 행사" : "위치 모름"} {noPlace.length}건
    </button>
  );

  return (
    <div className="relative flex h-full flex-col overflow-hidden lg:flex-row">
      {/* 머리글과 칩. PC 에서는 왼쪽 목록 칸의 맨 위가 된다. */}
      <section className="shrink-0 bg-surface px-4 pb-2 pt-3 lg:flex lg:w-[420px] lg:flex-col lg:overflow-y-auto lg:bg-ground lg:px-5 lg:pb-6 lg:pt-6">
        <p className="text-[14px] text-sub">
          {view.label} · {count}
        </p>
        {/* 세로가 아주 짧은 화면에서는 제목을 눈에 보이지 않게 두고(읽어 주는 도구에는 남는다) 그만큼을 지도에 준다. */}
        <h1 className="mb-3 mt-0.5 text-[22px] font-extrabold tracking-[-0.5px] max-lg:[@media(max-height:639px)]:sr-only lg:text-[26px]">
          {/* 날짜를 따로 고르면 '지금'이 아니므로 제목을 그날에 맞춘다 */}
          <span className="highlighter">{period === "pick" && picked !== todayKST() ? "그날" : "지금"}</span> 근처에서{" "}
          {period === "pick" && picked < todayKST() ? "열린 것" : period === "pick" && picked > todayKST() ? "열릴 것" : "열리는 것"}
        </h1>
        <div className="max-lg:[@media(max-height:639px)]:mt-2">{chips}</div>
        {desktop && (
          <div className="mt-4">
            {list}
            <p className="mt-3">{extra}</p>
          </div>
        )}
      </section>

      <div className="relative min-h-0 flex-1">
        <KakaoMap
          pins={pins}
          selected={panel?.kind === "spots" ? panel.keys : NONE}
          onSelect={selectPlace}
          stars={stars}
          onStar={selectStar}
          fitKey={loaded?.key ?? ""}
          fallback={fallback}
        />
        {/* 범례: 항상 보인다. 확인 수준은 색이 아니라 점선으로 구별한다. */}
        <ul className="absolute left-3 right-14 top-3 z-10 flex w-fit flex-wrap items-center gap-x-3 gap-y-1 rounded-control bg-surface px-3 py-2 text-[14px] font-semibold">
          <li className="flex items-center gap-1.5">
            <span className="inline-block h-3.5 w-3.5 rounded-full bg-blue" /> 공공
          </li>
          <li className="flex items-center gap-1.5">
            <span className="inline-block h-3.5 w-3.5 rounded-full bg-apricot shadow-[0_0_0_1.5px_var(--color-ink)]" /> 민간
          </li>
          <li className="flex items-center gap-1.5">
            <span className="inline-block h-3.5 w-3.5 rounded-full border-2 border-dashed border-ink" /> 공지 확인불가
          </li>
          <li className="hidden font-normal text-meta lg:block">숫자는 행사 수</li>
          {stars.length > 0 && (
            <>
              <li className="flex items-center gap-1">
                <StarSticker size={16} /> 관심 스팟
              </li>
              <li className="flex items-center gap-1.5">
                <span className="inline-block h-3.5 w-3.5 rounded-full border-[1.5px] border-dashed border-input-line" /> 행사 없음
              </li>
            </>
          )}
        </ul>
        {/* 지역을 고른 적이 없는 첫 방문: 왜 이 지역이 보이는지 밝히고 바꾸는 길을 준다 (2026-12-06 3차 베타테스트).
            지도 아래쪽의 지도 회사 표지를 가리지 않게 조금 띄운다. */}
        {view.unset && items !== null && (
          <div className="absolute inset-x-3 bottom-9 z-10 flex items-center gap-1.5 rounded-control bg-surface py-1.5 pl-3.5 pr-1 shadow-[0_0_0_1.5px_var(--color-ink),4px_4px_0_rgb(21_23_43/0.16)] lg:left-auto lg:right-14 lg:w-[440px]">
            <p className="min-w-0 flex-1 text-[14px] leading-[1.4]">
              <span className="max-sm:hidden">지역을 아직 고르지 않아 </span>시범 지역 <b>{view.label}</b>부터 보여 드려요
            </p>
            <button
              type="button"
              onClick={() => window.dispatchEvent(new Event(REGION_OPEN))}
              className="h-11 shrink-0 whitespace-nowrap rounded-tag bg-blue px-3 text-[15px] font-bold text-white"
            >
              지역 고르기
            </button>
            <button type="button" aria-label={`안내 닫고 ${view.label} 계속 보기`} onClick={() => setRegion(view.id)} className="grid h-11 w-10 shrink-0 place-items-center">
              <Icon name="close" size={18} />
            </button>
          </div>
        )}
        {/* PC: 지도 위에 떠 있는 상세 카드 */}
        {desktop && open && (
          <div className="absolute bottom-4 left-4 top-4 z-20 w-[372px] overflow-hidden rounded-[14px] bg-surface shadow-[0_0_0_1.5px_var(--color-ink),6px_6px_0_rgb(21_23_43/0.16)]">
            <ItemCard item={open} onBack={() => setOpen(null)} />
          </div>
        )}
      </div>

      {/* 모바일: 지금 진행 중인 것. 한 줄 띠가 기본이고, 세로가 넉넉한 화면에서만 카드 줄을 펴 둔다. */}
      {!desktop && (
        <section className={`shrink-0 bg-surface px-4 pt-1 ${stripOpen && ongoing.length ? "pb-3" : "pb-1"}`}>
          <div className="flex items-center gap-3">
            <h2 className="min-w-0 flex-1 text-[17px] font-bold">
              {nowOn.length ? (
                <button
                  type="button"
                  aria-expanded={stripOpen}
                  aria-controls="now-strip"
                  onClick={() => setStrip(!stripOpen)}
                  className="flex h-11 max-w-full items-center gap-1 text-left"
                >
                  <span className="truncate">
                    <span className="max-[379px]:hidden">지금 </span>진행 중 <span className="text-blue-text">{nowOn.length}건</span>
                  </span>
                  <Icon name="chevron" size={18} className={`shrink-0 ${stripOpen ? "" : "rotate-180"}`} />
                  <span className="sr-only">{stripOpen ? "카드 접기" : "카드 펴기"}</span>
                </button>
              ) : (
                <span className="flex h-11 items-center truncate">이 기간의 행사</span>
              )}
            </h2>
            {extra}
            <button
              type="button"
              onClick={() => {
                setOpen(null);
                setPanel(ALL);
              }}
              className="-my-2.5 shrink-0 whitespace-nowrap py-2.5 text-[15px] font-bold text-blue-text"
            >
              전체 보기
            </button>
          </div>
          {stripOpen && ongoing.length > 0 && (
            <ul id="now-strip" className="no-bar -mx-4 mt-1 flex gap-3 overflow-x-auto px-4 pb-1">
              {ongoing.map((it) => (
                <li key={it.id} className="w-[232px] shrink-0">
                  <button
                    type="button"
                    onClick={() => {
                      setPanel(ALL);
                      setOpen(it);
                    }}
                    className="block w-full overflow-hidden rounded-control text-left shadow-[inset_0_0_0_1px_#e6e8ef]"
                  >
                    <span className="flex items-center gap-2.5 p-2.5">
                      <Poster item={it} className="h-12 w-12" />
                      <span className="min-w-0">
                        <span className="block truncate text-[16px] font-bold">{it.title}</span>
                        <span className="block truncate text-[14px] text-meta">{it.place?.name ?? it.place_text ?? "장소 확인되지 않음"}</span>
                      </span>
                    </span>
                    <span className="tear flex items-center justify-between bg-butter px-3 py-1.5 text-[14px] font-bold">
                      <span>
                        <span className="font-print text-[17px] font-extrabold">{md(it.end_date ?? it.start_date)}</span>까지
                      </span>
                      {isFree(it) && <span>무료</span>}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {/* 모바일 목록 패널: 왼쪽에서 밀려 나온다. 오른쪽 남는 곳은 가림 바탕. */}
      {!desktop && (
        <div
          aria-hidden={!current}
          className={`absolute inset-0 z-20 flex transition-transform duration-200 ${current ? "translate-x-0" : "-translate-x-full"}`}
        >
          <aside aria-label="행사 목록" className="flex h-full w-[min(100%-54px,26rem)] flex-col overflow-hidden rounded-r-card bg-ground">
            {current &&
              (open ? (
                <ItemCard item={open} onBack={() => setOpen(null)} />
              ) : (
                <div className="min-h-0 flex-1 overflow-y-auto p-3">{list}</div>
              ))}
          </aside>
          <button type="button" aria-label="목록 닫기" onClick={closePanel} className="flex-1 bg-[#8e93a6]/70" />
        </div>
      )}
    </div>
  );
}
