"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { cardPath, openCard } from "@/lib/card";
import { formatRange } from "@/lib/dates";
import { UNKNOWN } from "@/lib/labels";
import { mergeSame } from "@/lib/merge";
import { shortName, useRegion } from "@/lib/region";
import { supabase } from "@/lib/supabase";
import { ITEM_COLUMNS, type Item } from "@/lib/types";
import Dialog from "./Dialog";
import Icon from "./Icon";
import { SaveButton } from "./ItemActions";
import { Badge, ErrorLine, Poster, statusOf } from "./ui";

const MAX = 20;

/**
 * 행사 찾기: 이미 알고 있는 행사를 이름이나 장소로 찾아 바로 찜한다 (2026-12-06 3차 베타테스트 의견).
 * 진행 중이거나 예정인 행사를 지역과 상관없이 찾는다. 찜한 행사는 캘린더의 '찜한 것만'에 모인다.
 */
export default function SearchDialog({ onClose }: { onClose: () => void }) {
  const view = useRegion();
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<{ word: string; rows: Item[]; more: boolean } | null>(null);
  const [fail, setFail] = useState(false);
  const word = query.trim().replace(/[%_,(){}"\\]/g, "");
  const ready = word.length >= 2;

  useEffect(() => {
    if (!ready) return;
    let alive = true;
    const timer = setTimeout(async () => {
      const { data, error } = await supabase()
        .from("item")
        .select(ITEM_COLUMNS)
        .neq("category", "benefit")
        .in("state", ["active", "changed"])
        .or(`title.ilike."%${word}%",place_text.ilike."%${word}%"`)
        .order("start_date")
        .limit(MAX * 2);
      if (!alive) return;
      setFail(Boolean(error));
      const rows = mergeSame((data as unknown as Item[]) ?? []);
      // 지금 보고 있는 지역의 행사를 앞에 둔다.
      const here = (it: Item) => (view.ids.includes(it.region_id) ? 0 : 1);
      rows.sort((a, b) => here(a) - here(b));
      setFound({ word, rows: rows.slice(0, MAX), more: rows.length > MAX });
    }, 300);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
    // view.ids 는 지역을 바꿀 때만 달라진다.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [word, ready]);

  const regionName = (id: string) => shortName(view.all.find((r) => r.id === id)?.name ?? "");
  const shown = ready && found?.word === word ? found : null;

  return (
    <Dialog title="행사 찾기" kicker="이름이나 장소로 찾아 바로 찜하기" onClose={onClose}>
      <div className="relative">
        <input
          data-autofocus
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="행사 이름이나 장소 (예: 빛초롱, 세종문화회관)"
          aria-label="행사 이름이나 장소로 찾기"
          className="field pr-12"
        />
        {query && (
          <button type="button" onClick={() => setQuery("")} aria-label="지우기" className="absolute right-0.5 top-0.5 grid h-11 w-11 place-items-center">
            <Icon name="close" size={20} />
          </button>
        )}
      </div>

      {!ready ? (
        <p className="mt-3 text-[15px] leading-[1.6] text-meta">
          두 글자 이상 적으면 진행 중이거나 예정인 행사를 모든 지역에서 찾아요. 찾은 행사에서 ‘찜’을 누르면 캘린더의 ‘찜한 것만’에 모여 내 일정처럼 볼 수 있어요.
        </p>
      ) : fail ? (
        <div className="mt-3">
          <ErrorLine>행사를 찾지 못했어요. 잠시 뒤 다시 적어 주세요.</ErrorLine>
        </div>
      ) : !shown ? (
        <p className="mt-3 text-[15px] text-meta">찾는 중…</p>
      ) : shown.rows.length === 0 ? (
        <div className="mt-3 rounded-card border-[1.5px] border-dashed border-dash bg-surface p-4">
          <p className="text-[17px] font-bold">‘{word}’(으)로 찾은 행사가 없어요</p>
          <p className="mt-1 text-[15px] leading-[1.6] text-meta">
            낱말을 줄이거나 장소 이름으로 찾아 보세요. 아직 싣지 못한 행사일 수도 있어요.{" "}
            <Link href="/report" onClick={onClose} className="font-bold text-blue-text underline">
              빠진 행사 알려 주기
            </Link>
          </p>
        </div>
      ) : (
        <>
          <p className="mt-3 text-[14px] text-meta">
            진행·예정 행사 {shown.rows.length}건{shown.more ? " (더 있어요. 낱말을 더 적으면 좁혀져요)" : ""}
          </p>
          <ul className="mt-2 space-y-2.5">
            {shown.rows.map((it) => {
              const status = statusOf(it);
              return (
                <li
                  key={it.id}
                  className={`relative flex items-center gap-2 bg-surface p-2.5 ${
                    it.verify_level === "unconfirmed" ? "rounded-card outline-dashed outline-[1.5px] -outline-offset-1 outline-ink" : "rounded-card"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => {
                      onClose();
                      if (!openCard(it.id)) router.push(cardPath(it.id));
                    }}
                    className="flex min-w-0 flex-1 items-center gap-3 text-left"
                  >
                    <Poster item={it} className="h-16 w-14" />
                    <span className="min-w-0 flex-1">
                      {status && <Badge tone={status.tone}>{status.label}</Badge>}
                      <span className="mt-0.5 line-clamp-2 text-[16px] font-bold leading-[1.3]">{it.title}</span>
                      <span className="line-clamp-1 text-[14px] text-meta">
                        {formatRange(it.start_date, it.end_date) || UNKNOWN}
                        {it.verify_level === "unconfirmed" ? " · 공지 확인불가" : ""}
                      </span>
                      <span className="line-clamp-1 text-[14px] text-meta">
                        {[regionName(it.region_id), it.place_text ?? "장소 확인되지 않음"].filter(Boolean).join(" · ")}
                      </span>
                    </span>
                  </button>
                  <SaveButton item={it} className="h-11 shrink-0 px-3" />
                </li>
              );
            })}
          </ul>
        </>
      )}
      <p className="mt-4 text-[14px] leading-[1.6] text-sub">끝난 행사는 캘린더의 ‘지난 행사’에서, 혜택은 혜택 메뉴에서 찾을 수 있어요.</p>
    </Dialog>
  );
}
