"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useUser } from "@/lib/auth";
import { downloadICS, icsDates } from "@/lib/ics";
import { supabase } from "@/lib/supabase";
import type { Item } from "@/lib/types";

const BUTTON = "rounded-md border border-line bg-surface px-3 py-2";

/** 상세 카드의 저장 단추와 캘린더 파일 내려받기. 저장은 로그인한 사람만, 캘린더는 누구나. */
export default function ItemActions({ item }: { item: Item }) {
  const user = useUser();
  const [saved, setSaved] = useState(false);
  const [note, setNote] = useState("");

  useEffect(() => {
    if (!user) return;
    let alive = true;
    supabase()
      .from("saved_item")
      .select("item_id")
      .eq("item_id", item.id)
      .then(({ data }) => alive && setSaved(Boolean(data?.length)));
    return () => {
      alive = false;
    };
  }, [user, item.id]);

  async function toggle() {
    if (!user) return;
    const table = supabase().from("saved_item");
    const { error } = saved
      ? await table.delete().eq("item_id", item.id).eq("user_id", user.id)
      : await table.insert({ user_id: user.id, item_id: item.id });
    if (error) setNote("저장하지 못했습니다. 잠시 뒤 다시 눌러 주세요.");
    else {
      setSaved(!saved);
      setNote("");
    }
  }

  return (
    <div className="mt-3 flex flex-wrap items-center gap-2 text-sm">
      {user ? (
        <button type="button" onClick={toggle} aria-pressed={saved} className={BUTTON}>
          {saved ? "★ 저장됨 (누르면 해제)" : "☆ 저장"}
        </button>
      ) : (
        <Link href="/me" className={BUTTON}>
          ☆ 저장 (로그인)
        </Link>
      )}
      {icsDates(item) && (
        <button type="button" onClick={() => downloadICS([item], "radar-event")} className={BUTTON}>
          캘린더 파일(.ics) 받기
        </button>
      )}
      {note && <span className="text-warn">{note}</span>}
    </div>
  );
}
