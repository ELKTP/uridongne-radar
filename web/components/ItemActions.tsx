"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useUser } from "@/lib/auth";
import { downloadICS, googleCalendarUrl, icsDates } from "@/lib/ics";
import { supabase } from "@/lib/supabase";
import type { Item } from "@/lib/types";

const BUTTON = "rounded-md border border-line bg-surface px-3 py-2";

/** 캘린더 파일을 어디서 열 수 있는지의 안내. */
export function CalendarHelp() {
  return (
    <details className="mt-2 text-muted">
      <summary className="cursor-pointer underline">캘린더 파일(.ics)은 어디서 여나요?</summary>
      <ul className="mt-1 list-disc space-y-1 pl-5">
        <li>여러 캘린더 앱이 함께 쓰는 일정 파일입니다. 받은 파일을 캘린더에 ‘가져오기’ 하면 일정이 들어갑니다.</li>
        <li>휴대전화: 받은 파일을 누르면 기본 캘린더 앱(삼성 캘린더, 아이폰 캘린더 등)이 일정 추가를 묻습니다.</li>
        <li>PC: Google 캘린더(설정 → 가져오기/내보내기), 네이버 캘린더, Outlook, 맥의 캘린더에서 가져올 수 있습니다.</li>
        <li>Google 캘린더를 쓰면 파일 없이 ‘Google 캘린더에 넣기’를 누르는 쪽이 빠릅니다.</li>
        <li>시간은 원문 표기가 제각각이라 ‘종일 일정’으로 들어갑니다. 정확한 시간은 원문에서 확인하세요.</li>
      </ul>
    </details>
  );
}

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

  const google = googleCalendarUrl(item, typeof window === "undefined" ? "" : window.location.origin);

  return (
    <div className="mt-3 text-sm">
    <div className="flex flex-wrap items-center gap-2">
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
      {google && (
        <a href={google} target="_blank" rel="noopener noreferrer" className={BUTTON}>
          Google 캘린더에 넣기 ↗
        </a>
      )}
      {note && <span className="text-warn">{note}</span>}
    </div>
      {google && <CalendarHelp />}
    </div>
  );
}
