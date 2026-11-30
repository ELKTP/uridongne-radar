import { createClient, type SupabaseClient } from "@supabase/supabase-js";

// 공개 키만 쓴다. 누가 무엇을 읽고 쓸 수 있는지는 데이터베이스의 행 수준 보안이 정한다.
const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;

let client: SupabaseClient | null = null;

export function supabase(): SupabaseClient {
  if (!url || !key) {
    throw new Error("Supabase 공개 주소와 공개 키가 설정되지 않았습니다.");
  }
  client ??= createClient(url, key);
  return client;
}

export const REGION_ID = "seoul-jongno";
