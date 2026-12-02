"use client";

import { useEffect, useState } from "react";
import { REGION_ID, supabase } from "./supabase";

// 지금 보고 있는 지역. 브라우저에 기억해 두고, 로그인한 사람은 거주 지역으로 맞춘다.
// 시범 지역(종로구)은 모든 기능이, 그 밖의 자치구는 공공 API 정보만 열려 있다.

export type Region = { id: string; name: string; status: "pilot" | "building" | "running" | "waiting" };

const KEY = "radar.region";
const EVENT = "radar-region";
let cache: Region[] | null = null;

export function currentRegion(): string {
  return (typeof window !== "undefined" && localStorage.getItem(KEY)) || REGION_ID;
}

export function hasChosenRegion(): boolean {
  return typeof window !== "undefined" && localStorage.getItem(KEY) !== null;
}

export function setRegion(id: string): void {
  localStorage.setItem(KEY, id);
  window.dispatchEvent(new Event(EVENT));
}

/** [지금 지역 id, 고를 수 있는 지역 목록]. 지역을 바꾸면 이 훅을 쓰는 화면이 모두 다시 그려진다. */
export function useRegion(): [string, Region[]] {
  const [id, setId] = useState(currentRegion);
  const [regions, setRegions] = useState<Region[]>(cache ?? []);

  useEffect(() => {
    const sync = () => setId(currentRegion());
    window.addEventListener(EVENT, sync);
    window.addEventListener("storage", sync);
    if (!cache) {
      supabase()
        .from("region")
        .select("id,name,status")
        .like("id", "seoul-%")
        .order("name")
        .then(({ data }) => {
          cache = (data as Region[]) ?? [];
          setRegions(cache);
        });
    }
    return () => {
      window.removeEventListener(EVENT, sync);
      window.removeEventListener("storage", sync);
    };
  }, []);

  return [id, regions];
}

export const shortName = (name: string) => name.replace(/^서울 /, "");
