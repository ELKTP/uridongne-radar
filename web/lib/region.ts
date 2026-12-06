"use client";

import { useEffect, useMemo, useState } from "react";
import { REGION_ID, supabase } from "./supabase";

// 지금 보고 있는 지역.
// - 로그인한 사람: 목록에는 거주 지역과 내가 더한 관심 지역만 보인다 (정보가 너무 많지 않게).
//   그 밖의 지역은 '다른 지역 둘러보기'로 잠깐 볼 수 있다 (2026-12-05 베타테스트 반영).
// - 운영자와 로그인하지 않은 사람: 모든 지역을 고를 수 있다.
// 항목은 모두 공개 정보라서 이 제한은 보안이 아니라 보기 편하게 하려는 것이다.

export type Region = { id: string; name: string; status: "pilot" | "building" | "running" | "waiting" };
export type Me = { home: string | null; regions: string[]; operator: boolean };

export const MINE = "mine"; // 고른 값이 이것이면 '내 지역 모두'
const KEY = "radar.region";
const EVENT = "radar-region";
/** 머리글의 지역 목록을 펴 달라는 신호 (지도 화면의 '지역 고르기' 단추가 보낸다). */
export const REGION_OPEN = "radar-region-open";
const PROVINCE_LABEL: Record<string, string> = { seoul: "서울시", gyeonggi: "경기도", incheon: "인천시", kr: "전국" };

let allRegions: Region[] | null = null;
let me: Me | null | undefined; // undefined: 아직 모름, null: 로그인하지 않음

const stored = () => (typeof window !== "undefined" && localStorage.getItem(KEY)) || "";
const notify = () => window.dispatchEvent(new Event(EVENT));

export function setRegion(id: string): void {
  localStorage.setItem(KEY, id);
  notify();
}

/** 내 프로필의 지역 설정을 다시 읽는다. 내 정보 화면에서 지역을 바꾼 뒤에 부른다. */
export async function refreshMe(): Promise<void> {
  const db = supabase();
  const { data: session } = await db.auth.getSession();
  const user = session.session?.user;
  if (!user) me = null;
  else {
    const base = await db.from("profile").select("home_dong,is_operator").eq("user_id", user.id).maybeSingle();
    // regions 칸은 0003 을 적용한 뒤에 생긴다. 없으면 관심 지역 없이 돈다.
    const extra = await db.from("profile").select("regions").eq("user_id", user.id).maybeSingle();
    me = {
      home: base.data?.home_dong ?? null,
      operator: Boolean(base.data?.is_operator),
      regions: (extra.data?.regions as string[] | undefined) ?? [],
    };
  }
  notify();
}

export function provinceLabel(id: string): string {
  return PROVINCE_LABEL[id] ?? id;
}

export const shortName = (name: string) => name.replace(/^(서울|경기|인천) /, "");

export type RegionView = {
  id: string; // 고른 값 (지역 id 또는 MINE)
  ids: string[]; // 실제로 조회할 지역들
  label: string;
  options: { id: string; name: string }[];
  all: Region[];
  limited: boolean; // 목록에 내 지역만 보이는 상태인가
  browsing: boolean; // 내 지역이 아닌 곳을 둘러보는 중인가
  unset: boolean; // 고른 지역도 거주 지역도 없어 시범 지역을 대신 보이는 중인가
  mine: string[];
  status: (id: string) => Region["status"] | undefined;
};

/** 지역을 바꾸면 이 훅을 쓰는 화면이 모두 다시 그려진다. */
export function useRegion(): RegionView {
  const [, bump] = useState(0);
  const [mounted, setMounted] = useState(false); // 서버가 그린 화면과 처음에는 똑같이 그린다

  useEffect(() => {
    const sync = () => bump((n) => n + 1);
    const timer = setTimeout(() => setMounted(true), 0);
    window.addEventListener(EVENT, sync);
    window.addEventListener("storage", sync);
    const db = supabase();
    if (!allRegions) {
      db.from("region")
        .select("id,name,status")
        .like("id", "%-%")
        .order("name")
        .then(({ data }) => {
          allRegions = (data as Region[]) ?? [];
          sync();
        });
    }
    if (me === undefined) refreshMe();
    const { data } = db.auth.onAuthStateChange(() => {
      refreshMe();
    });
    return () => {
      clearTimeout(timer);
      window.removeEventListener(EVENT, sync);
      window.removeEventListener("storage", sync);
      data.subscription.unsubscribe();
    };
  }, []);

  const all = allRegions ?? [];
  const home = me?.home ?? null;
  const picked = mounted ? stored() : "";
  const mineKey = [home, ...(me?.regions ?? [])].filter(Boolean).join(",");
  const known = me !== undefined; // 로그인 여부를 알게 됐는가

  return useMemo(() => {
    const mine = [...new Set(mineKey ? mineKey.split(",") : [])];
    const limited = Boolean(me && !me.operator && home);
    const name = (rid: string) => all.find((r) => r.id === rid)?.name ?? rid;
    let id = picked || home || REGION_ID;
    // 저장된 값이 없는 지역이면(지역 목록을 읽은 뒤에만 판단) 거주 지역으로 돌린다.
    if (limited && id !== MINE && !mine.includes(id) && all.length && !all.some((r) => r.id === id)) id = home as string;
    if (id === MINE && mine.length < 2) id = home || REGION_ID;
    const browsing = limited && all.length > 0 && id !== MINE && !mine.includes(id);
    const options = limited
      ? [
          ...(mine.length > 1 ? [{ id: MINE, name: "내 지역 모두" }] : []),
          ...mine.map((rid) => ({ id: rid, name: name(rid) })),
          ...(browsing ? [{ id, name: name(id) }] : []),
        ]
      : all.map((r) => ({ id: r.id, name: r.name + (r.status === "pilot" ? " (시범)" : "") }));
    return {
      id,
      ids: id === MINE ? mine : [id],
      label: id === MINE ? "내 지역" : shortName(name(id)),
      options,
      all,
      limited,
      browsing,
      unset: mounted && known && !picked && !home,
      mine,
      status: (rid: string) => all.find((r) => r.id === rid)?.status,
    };
    // allRegions·me 는 모듈 변수라 bump 로 다시 그릴 때 새 값이 읽힌다.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [all.length, picked, home, mineKey, me?.operator, mounted, known]);
}
