"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useUser } from "@/lib/auth";
import { rememberHere } from "@/lib/card";
import { downloadICS, googleCalendarUrl, icsDates } from "@/lib/ics";
import { supabase } from "@/lib/supabase";
import type { Item } from "@/lib/types";
import Icon from "./Icon";
import { BTN_QUIET, ErrorLine } from "./ui";

/** 캘린더 파일을 어디서 열 수 있는지의 안내. */
export function CalendarHelp() {
  return (
    <details className="mt-2 text-[14px] text-meta">
      <summary className="cursor-pointer underline">캘린더 파일(.ics)은 어디서 여나요?</summary>
      <ul className="mt-1 list-disc space-y-1 pl-5">
        <li>여러 캘린더 앱이 함께 쓰는 일정 파일입니다. 받은 파일을 캘린더에 ‘가져오기’ 하면 일정이 들어갑니다.</li>
        <li>휴대전화: 받은 파일을 누르면 기본 캘린더 앱(삼성 캘린더, 아이폰 캘린더 등)이 일정 추가를 묻습니다.</li>
        <li>PC: Google 캘린더(설정 → 가져오기/내보내기), 네이버 캘린더, Outlook, 맥의 캘린더에서 가져올 수 있습니다.</li>
        <li>Google 캘린더를 쓰면 파일 없이 ‘Google 캘린더’를 누르는 쪽이 빠릅니다.</li>
        <li>시간은 원문 표기가 제각각이라 ‘종일 일정’으로 들어갑니다. 정확한 시간은 원문에서 확인하세요.</li>
      </ul>
    </details>
  );
}

/** 찜 단추. 로그인한 사람만 찜할 수 있다. 실패하면 단추 위에 띠로 알린다. */
export function SaveButton({ item, className = "" }: { item: Item; className?: string }) {
  const user = useUser();
  const [saved, setSaved] = useState(false);
  const [failed, setFailed] = useState(false);
  const [ask, setAsk] = useState(false); // 로그인하지 않은 사람이 눌렀을 때의 안내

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
    setFailed(Boolean(error));
    if (!error) setSaved(!saved);
  }

  const look = `inline-flex items-center justify-center gap-1.5 rounded-control px-4 text-[16px] font-bold shadow-[inset_0_0_0_1.5px_var(--color-ink)] ${
    saved ? "bg-butter text-ink" : "bg-surface text-ink"
  } ${className}`;
  if (!user)
    return (
      <>
        {ask && (
          <div role="status" className="absolute inset-x-3 bottom-full mb-2 rounded-control bg-ink px-4 py-3 text-[15px] leading-[1.5] text-surface">
            찜은 로그인하면 쓸 수 있어요.{" "}
            <Link href="/me" onClick={rememberHere} className="whitespace-nowrap font-bold underline">
              로그인하러 가기
            </Link>
            <span className="block text-[13px] opacity-80">로그인하면 보던 화면으로 돌아와요</span>
          </div>
        )}
        <button type="button" onClick={() => setAsk(!ask)} aria-expanded={ask} aria-label="찜하기 (로그인이 필요해요)" className={look}>
          <Icon name="bookmark" /> 찜
        </button>
      </>
    );
  return (
    <>
      {failed && (
        <div className="absolute inset-x-3 bottom-full mb-2">
          <ErrorLine onRetry={toggle}>찜을 저장하지 못했어요</ErrorLine>
        </div>
      )}
      <button type="button" onClick={toggle} aria-pressed={saved} aria-label={saved ? "찜 해제" : "찜하기"} className={look}>
        <Icon name="bookmark" fill={saved} /> {saved ? "찜함" : "찜"}
      </button>
    </>
  );
}

/** 캘린더로 내보내기 2종 (.ics 파일, Google 캘린더)을 반반 놓는다. 누구나 쓸 수 있다. */
export default function ItemActions({ item }: { item: Item }) {
  const google = googleCalendarUrl(item, typeof window === "undefined" ? "" : window.location.origin);
  if (!icsDates(item) && !google) return null;
  return (
    <div>
      <div className="grid grid-cols-2 gap-2">
        {icsDates(item) && (
          <button type="button" onClick={() => downloadICS([item], "radar-event")} className={`${BTN_QUIET} whitespace-nowrap px-2`}>
            <Icon name="download" size={20} /> .ics 파일
          </button>
        )}
        {google && (
          <a href={google} target="_blank" rel="noopener noreferrer" className={`${BTN_QUIET} whitespace-nowrap px-2`}>
            <Icon name="arrow" size={18} /> Google 캘린더
          </a>
        )}
      </div>
      <CalendarHelp />
    </div>
  );
}

/** 목록 줄에서 쓰는 내보내기 메뉴: 단추 아래에 겹쳐 뜬다. */
export function ExportMenu({ item }: { item: Item }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const google = googleCalendarUrl(item, typeof window === "undefined" ? "" : window.location.origin);

  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    const key = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("pointerdown", away);
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("pointerdown", away);
      window.removeEventListener("keydown", key);
    };
  }, [open]);

  if (!icsDates(item) && !google) return null;
  const row = "flex h-12 w-full items-center gap-3 rounded-tag px-3 text-left text-[16px] font-semibold hover:bg-chip";
  return (
    <div ref={box} className="relative inline-block">
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className={`inline-flex h-11 items-center gap-1.5 rounded-control bg-surface px-3 text-[15px] font-semibold ${
          open ? "shadow-[inset_0_0_0_1.5px_var(--color-ink)]" : "shadow-[inset_0_0_0_1px_var(--color-input-line)]"
        }`}
      >
        <Icon name="calendar" size={18} /> 캘린더로 내보내기
        <Icon name="chevron" size={18} className={open ? "rotate-180" : ""} />
      </button>
      {open && (
        <div role="menu" className="absolute left-0 top-full z-20 mt-1.5 w-[264px] rounded-control bg-surface p-1.5 shadow-hard-soft ring-[1.5px] ring-ink">
          {icsDates(item) && (
            <button
              type="button"
              role="menuitem"
              onClick={() => {
                downloadICS([item], "radar-event");
                setOpen(false);
              }}
              className={row}
            >
              <Icon name="download" size={20} /> .ics 파일 받기
            </button>
          )}
          {google && (
            <a role="menuitem" href={google} target="_blank" rel="noopener noreferrer" onClick={() => setOpen(false)} className={row}>
              <Icon name="arrow" size={20} /> Google 캘린더에 추가
            </a>
          )}
        </div>
      )}
    </div>
  );
}
