"use client";

import { useEffect, useState } from "react";
import { supabase } from "./supabase";
import type { Item } from "./types";

// '나와의 관련' (docs/05 5·7장). 보이는 항목은 그대로 두고, 내 관심 스팟·관심 분야와 맞는 것을 위로 올린다.
// 규칙으로만 계산한다. 프로필을 밖으로 보내지 않는다.

export type Prefs = { spots: { id: string; name: string; aliases?: string[] }[]; interests: string[] };

const EVENT = "radar-prefs";
let cache: Prefs | null = null;
const squash = (text: string | null | undefined) => (text ?? "").replace(/\s+/g, "");

export async function refreshPrefs(): Promise<void> {
  const db = supabase();
  const { data: session } = await db.auth.getSession();
  const user = session.session?.user;
  if (!user) cache = null;
  else {
    const [profile, mine] = await Promise.all([
      db.from("profile").select("interests").eq("user_id", user.id).maybeSingle(),
      db.from("user_spot").select("spot:spot_id(id,name,type,aliases)"),
    ]);
    const spots = ((mine.data ?? []) as unknown as { spot: { id: string; name: string; type: string | null; aliases: string[] } | null }[])
      .flatMap((r) => (r.spot && r.spot.type !== "지역" ? [r.spot] : [])); // 지역 전체를 가리키는 spot 은 모든 항목과 맞아 버리므로 뺀다
    cache = { interests: (profile.data?.interests as string[]) ?? [], spots };
  }
  window.dispatchEvent(new Event(EVENT));
}

/** 로그인한 사람의 관심 스팟과 관심 분야. 로그인하지 않았으면 null. */
export function usePrefs(): Prefs | null {
  const [, bump] = useState(0);
  useEffect(() => {
    const sync = () => bump((n) => n + 1);
    window.addEventListener(EVENT, sync);
    if (!cache) refreshPrefs();
    const { data } = supabase().auth.onAuthStateChange(() => {
      refreshPrefs();
    });
    return () => {
      window.removeEventListener(EVENT, sync);
      data.subscription.unsubscribe();
    };
  }, []);
  return cache;
}

/** 이 항목이 그 장소의 행사인가: 연결된 spot 이거나, 장소 이름이나 별칭('DDP')이 제목·장소 표기에 글자 그대로 있다. */
export function atSpot(item: Item, spot: { id: string; name: string; aliases?: string[] }): boolean {
  if (item.spot_id === spot.id) return true;
  const where = squash(item.title) + squash(item.place_text);
  return [...spot.name.split("·"), ...(spot.aliases ?? [])].some((part) => {
    const key = squash(part.replace("일대", ""));
    return key.length >= 2 && where.includes(key);
  });
}

export type Relevance = { score: number; reasons: string[] };

/** 이 항목이 나와 관련된 까닭. 관심 스팟이 관심 분야보다 앞선다. */
export function relevance(item: Item, prefs: Prefs | null): Relevance {
  if (!prefs) return { score: 0, reasons: [] };
  // 장소 이름이 제목이나 장소 표기에 글자 그대로 있을 때만 맞는 것으로 본다. '삼청동·북촌'은 둘 다 본다.
  const spot = prefs.spots.find((s) => atSpot(item, s));
  const fields = (item.interests ?? []).filter((x) => prefs.interests.includes(x));
  const reasons = [
    ...(spot ? [`관심 스팟(${spot.name})`] : []),
    ...(fields.length ? [`관심 분야(${fields.join("·")})`] : []),
  ];
  return { score: (spot ? 2 : 0) + (fields.length ? 1 : 0), reasons };
}
