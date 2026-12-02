"use client";

import type { User } from "@supabase/supabase-js";
import { useEffect, useState } from "react";
import { supabase } from "./supabase";

// 소셜 로그인 1종 (docs/05 6장). Supabase 의 Authentication → Providers 에서 켠 것과 같아야 한다.
export const PROVIDER = (process.env.NEXT_PUBLIC_AUTH_PROVIDER ?? "google") as "google" | "kakao";
export const PROVIDER_LABEL = { google: "Google", kakao: "카카오" }[PROVIDER];

const CONSENT_KEY = "radar.consent_at";

/** 로그인한 사용자. 아직 확인 중이면 undefined, 로그인하지 않았으면 null. */
export function useUser(): User | null | undefined {
  const [user, setUser] = useState<User | null | undefined>(undefined);
  useEffect(() => {
    const auth = supabase().auth;
    auth.getSession().then(({ data }) => setUser(data.session?.user ?? null));
    const { data } = auth.onAuthStateChange((_event, session) => setUser(session?.user ?? null));
    return () => data.subscription.unsubscribe();
  }, []);
  return user;
}

/** 동의한 시각을 적어 두고 소셜 로그인으로 보낸다. 돌아오면 /me 가 프로필을 만든다. */
export async function signIn(): Promise<string | null> {
  localStorage.setItem(CONSENT_KEY, new Date().toISOString());
  const { error } = await supabase().auth.signInWithOAuth({
    provider: PROVIDER,
    options: { redirectTo: `${window.location.origin}/me` },
  });
  return error ? "로그인을 시작하지 못했습니다. 잠시 뒤 다시 눌러 주세요." : null;
}

export function takeConsent(): string | null {
  const at = localStorage.getItem(CONSENT_KEY);
  localStorage.removeItem(CONSENT_KEY);
  return at;
}

export async function signOut(): Promise<void> {
  await supabase().auth.signOut();
}
