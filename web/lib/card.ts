"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { supabase } from "./supabase";
import { ITEM_COLUMNS, type Item } from "./types";

const PARAM = "item";
const OPEN = "radar-card"; // 주소를 바꾼 뒤 카드를 쓰는 화면에 알리는 신호
let screens = 0; // 지금 카드를 쓰는 화면의 수

/** 그 행사의 카드가 바로 열리는 지도 화면 주소. */
export const cardPath = (id: string) => `/?${PARAM}=${encodeURIComponent(id)}`;

/**
 * 화면 밖(머리글의 행사 찾기)에서 그 행사의 카드를 연다.
 * 지금 화면이 카드를 쓰면 그 자리에서 열고 true 를 돌려준다.
 * 카드를 쓰지 않는 화면(안내·내 정보)이면 false: 부른 쪽이 cardPath 로 옮겨 간다.
 */
export function openCard(id: string): boolean {
  if (!screens) return false;
  const url = new URL(window.location.href);
  url.searchParams.set(PARAM, id);
  window.history.pushState(null, "", url);
  window.dispatchEvent(new Event(OPEN));
  return true;
}

function idInUrl(): string | null {
  return new URL(window.location.href).searchParams.get(PARAM);
}

async function load(id: string): Promise<Item | null> {
  const { data } = await supabase()
    .from("item")
    .select(`${ITEM_COLUMNS},place:place_id(id,name,lat,lng)`)
    .eq("id", id)
    .neq("state", "hidden")
    .maybeSingle();
  return (data as unknown as Item) ?? null;
}

/**
 * 상세 카드의 열림 상태. useState 와 같은 꼴로 쓴다.
 * 카드를 열 때 주소에 ?item=<id> 를 남긴다. 그래서
 *  - 브라우저의 뒤로 가기와 Esc 로 카드만 닫히고 (목록·필터는 그대로),
 *  - 그 주소를 다른 사람에게 보내면 같은 행사가 바로 열린다.
 * (2026-12-05 2차 베타테스트: 뒤로 가기를 누르면 화면이 통째로 바뀌고 필터가 풀림)
 */
export function useCard(): [Item | null, (item: Item | null) => void] {
  const [open, setOpen] = useState<Item | null>(null);
  const pushed = useRef(false); // 이 화면에서 방문 기록을 한 칸 쌓았는가

  const show = useCallback((item: Item | null) => {
    const url = new URL(window.location.href);
    const had = url.searchParams.has(PARAM);
    if (item) {
      url.searchParams.set(PARAM, item.id);
      if (had) window.history.replaceState(null, "", url);
      else {
        window.history.pushState(null, "", url);
        pushed.current = true;
      }
      setOpen(item);
      return;
    }
    setOpen(null);
    if (!had) return;
    if (pushed.current) {
      pushed.current = false;
      window.history.back();
    } else {
      url.searchParams.delete(PARAM); // 주소로 바로 들어온 경우: 돌아갈 칸이 없으니 주소만 고친다
      window.history.replaceState(null, "", url);
    }
  }, []);

  useEffect(() => {
    let alive = true;
    const sync = () => {
      const id = idInUrl();
      if (!id) {
        pushed.current = false;
        setOpen(null);
        return;
      }
      load(id).then((item) => alive && idInUrl() === id && setOpen(item));
    };
    if (idInUrl()) sync(); // 주소로 바로 들어온 경우
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape" && idInUrl() && !e.defaultPrevented) show(null);
    };
    const jump = () => {
      pushed.current = true; // openCard 가 방문 기록을 한 칸 쌓았다
      sync();
    };
    screens += 1;
    window.addEventListener("popstate", sync);
    window.addEventListener(OPEN, jump);
    window.addEventListener("keydown", key);
    return () => {
      alive = false;
      screens -= 1;
      window.removeEventListener(OPEN, jump);
      window.removeEventListener("popstate", sync);
      window.removeEventListener("keydown", key);
    };
  }, [show]);

  return [open, show];
}

const BACK = "radar.back";

/** 로그인하러 가기 전에 지금 보던 주소를 적어 둔다 (로그인한 뒤 돌아오려고). */
export function rememberHere() {
  try {
    sessionStorage.setItem(BACK, `${Date.now()}|${window.location.pathname}${window.location.search}`);
  } catch {
    // 저장소를 못 쓰는 환경에서는 돌아오지 않을 뿐이다
  }
}

/** 적어 둔 주소를 꺼내고 지운다. 없거나 오래됐으면 null. 이 누리집 안의 주소만 돌려준다. */
export function takeBack(): string | null {
  try {
    const [at, path = ""] = (sessionStorage.getItem(BACK) ?? "").split("|", 2);
    sessionStorage.removeItem(BACK);
    const fresh = Date.now() - Number(at) < 15 * 60 * 1000; // 15분이 지난 것은 잊는다
    return fresh && path.startsWith("/") && !path.startsWith("//") && !path.startsWith("/me") ? path : null;
  } catch {
    return null;
  }
}
