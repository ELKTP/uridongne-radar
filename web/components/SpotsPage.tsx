"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useUser } from "@/lib/auth";
import { addDays, todayKST } from "@/lib/dates";
import { useRegion } from "@/lib/region";
import { atSpot, refreshPrefs, usePrefs } from "@/lib/relevance";
import { rememberHere } from "@/lib/card";
import { supabase } from "@/lib/supabase";
import { useCard } from "@/lib/card";
import { ITEM_COLUMNS, type Item } from "@/lib/types";
import DetailDrawer from "./DetailDrawer";
import Icon, { StarSticker } from "./Icon";
import SpotAdd from "./SpotAdd";
import { Badge, Band, ErrorLine, Poster, Skeleton, isFree, mdw } from "./ui";

function Count({ label, n, hot = false }: { label: string; n: number; hot?: boolean }) {
  return (
    <div className={`rounded-cell px-3 py-2 ${hot ? "bg-butter" : "bg-chip"}`}>
      <p className="text-[14px] text-meta">{label}</p>
      <p className="font-print text-[22px] font-extrabold leading-[1.15]">{n}</p>
    </div>
  );
}

const STEPS: [string, string][] = [
  ["자주 가는 장소를 골라요", "도서관·미술관·광장·시장처럼 자주 가는 곳을 이름으로 찾아 넣어요. 개수 제한은 없어요."],
  ["그곳의 행사만 모아 봐요", "장소마다 진행 중·예정·최근 종료 건수와 대표 행사를 이 화면에 모아 보여 줘요."],
  ["지도와 목록에서 먼저 보여요", "지도에는 별이 붙고, 목록에서는 관심 스팟의 행사가 위로 올라와요."],
];
type Hot = { spot: { id: string; name: string }; count: number; lead: Item };

/** 관심 스팟: 내가 고른 장소마다 진행 중·예정·종료 건수와 대표 행사를 보인다. */
export default function SpotsPage() {
  const user = useUser();
  const prefs = usePrefs();
  const view = useRegion();
  const today = todayKST();
  const [items, setItems] = useState<Item[] | null>(null);
  const [open, setOpen] = useCard();
  const [adding, setAdding] = useState(false);
  const [fail, setFail] = useState("");
  // 거주 지역이 맨 앞에 오게 (장소 제안 양식의 기본값이 된다)
  const regions = (view.mine.length ? view.mine : view.ids).flatMap((id) => view.all.filter((r) => r.id === id));

  async function remove(id: string) {
    if (!user) return;
    const { error } = await supabase().from("user_spot").delete().eq("user_id", user.id).eq("spot_id", id);
    setFail(error ? "관심 스팟에서 빼지 못했어요. 잠시 뒤 다시 눌러 주세요." : "");
    if (!error) refreshPrefs();
  }
  const addButton = (look: string) =>
    user ? (
      <button type="button" onClick={() => setAdding(true)} className={look}>
        <Icon name="plus" size={18} /> 장소 추가
      </button>
    ) : (
      <Link href="/me" className={look}>
        로그인하고 고르기
      </Link>
    );
  const spots = prefs?.spots;
  const has = Boolean(spots?.length);

  // 아직 고른 장소가 없는 사람(로그인 전 포함)에게: 지금 보는 지역에서 행사가 많이 열리는 장소를 미리 보인다.
  const [hot, setHot] = useState<{ key: string; rows: Hot[] } | null>(null);
  const regionKey = view.ids.join(",");
  const guide = user !== undefined && (!user || !has);
  useEffect(() => {
    if (!guide) return;
    let alive = true;
    (async () => {
      const db = supabase();
      const ids = regionKey.split(",");
      const [places, events] = await Promise.all([
        db.from("spot").select("id,name,type,aliases").eq("status", "active").in("region_id", ids).limit(1000),
        db.from("item").select(ITEM_COLUMNS).in("region_id", ids).neq("category", "benefit").in("state", ["active", "changed"]).order("end_date").limit(1000),
      ]);
      if (!alive) return;
      const live = ((events.data as unknown as Item[]) ?? []).filter((it) => (it.end_date ?? it.start_date ?? "") >= today);
      const rows = ((places.data ?? []) as { id: string; name: string; type: string | null; aliases: string[] | null }[])
        .filter((s) => s.type !== "지역")
        .map((s) => {
          const mine = live.filter((it) => atSpot(it, { id: s.id, name: s.name, aliases: s.aliases ?? [] }));
          return { spot: s, count: mine.length, lead: mine[0] };
        })
        .filter((r) => r.count > 0)
        .sort((a, b) => b.count - a.count || a.spot.name.localeCompare(b.spot.name))
        .slice(0, 6);
      setHot({ key: regionKey, rows });
    })();
    return () => {
      alive = false;
    };
  }, [guide, regionKey, today]);
  const hotRows = hot?.key === regionKey ? hot.rows : null;

  async function pick(id: string) {
    if (!user) return;
    const { error } = await supabase().from("user_spot").insert({ user_id: user.id, spot_id: id });
    setFail(error ? "관심 스팟에 넣지 못했어요. 잠시 뒤 다시 눌러 주세요." : "");
    if (!error) refreshPrefs();
  }

  useEffect(() => {
    if (!has) return;
    let alive = true;
    (async () => {
      // 관심 스팟은 지역과 상관없이 고를 수 있으므로 지역으로 거르지 않는다. 최근 60일에 끝난 것부터 앞으로 열릴 것까지.
      const { data } = await supabase()
        .from("item")
        .select(ITEM_COLUMNS)
        .neq("category", "benefit")
        .in("state", ["active", "changed", "expired"])
        .gte("end_date", addDays(today, -60))
        .order("start_date")
        .limit(3000);
      if (alive) setItems((data as unknown as Item[]) ?? []);
    })();
    return () => {
      alive = false;
    };
  }, [has, today]);

  const cards = useMemo(
    () =>
      (spots ?? []).map((spot) => {
        const mine = (items ?? []).filter((it) => atSpot(it, spot));
        const now = mine.filter((it) => (it.start_date ?? "") <= today && (it.end_date ?? "") >= today);
        const next = mine.filter((it) => (it.start_date ?? "") > today);
        const past = mine.filter((it) => (it.end_date ?? "") < today);
        // 대표: 곧 끝나는 진행 중 행사
        const lead = [...now].sort((a, b) => (a.end_date ?? "").localeCompare(b.end_date ?? ""))[0];
        return { spot, now, next, past, lead, upcoming: next[0] };
      }),
    [spots, items, today],
  );

  return (
    <div className="relative h-full overflow-hidden">
      <div className="h-full overflow-y-auto">
        <Band
          tone="blue"
          kicker={`${view.label} · 내가 고른 장소 ${spots?.length ?? 0}곳`}
          title={
            <span className="inline-flex items-center gap-2">
              관심 스팟 <StarSticker size={30} className="rotate-[8deg]" />
            </span>
          }
        >
          {user && has && <span className="on-dark">{addButton("inline-flex h-11 items-center gap-1.5 rounded-control bg-surface px-4 text-[16px] font-bold text-ink")}</span>}
        </Band>

        <div className="mx-auto max-w-[1200px] px-4 py-4 lg:px-8 lg:py-6">
          {fail && (
            <div className="mb-3">
              <ErrorLine>{fail}</ErrorLine>
            </div>
          )}
          {user === undefined ? (
            <Skeleton rows={2} />
          ) : !user || !has ? (
            <div className="space-y-4">
              {/* 빈 화면 대신 쓰는 법과 다음에 할 일을 보인다 (2026-12-06 3차 베타테스트: 첫 방문자가 막막하다는 의견) */}
              <section className="rounded-card bg-surface p-4 lg:p-5">
                <h2 className="text-[19px] font-bold">관심 스팟은 이렇게 써요</h2>
                <ol className="mt-3 grid gap-3 lg:grid-cols-3 lg:gap-4">
                  {STEPS.map(([title, note], i) => (
                    <li key={title} className="flex gap-3">
                      <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-butter font-print text-[17px] font-extrabold shadow-[inset_0_0_0_1.5px_var(--color-ink)]">
                        {i + 1}
                      </span>
                      <span className="min-w-0">
                        <span className="block text-[16px] font-bold">{title}</span>
                        <span className="mt-0.5 block text-[15px] leading-[1.55] text-meta">{note}</span>
                      </span>
                    </li>
                  ))}
                </ol>
                <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-line pt-4">
                  {user ? (
                    addButton("press inline-flex h-12 items-center gap-1.5 rounded-control bg-blue px-4 text-[16px] font-bold text-white shadow-[inset_0_0_0_1.5px_var(--color-ink)]")
                  ) : (
                    <Link
                      href="/me"
                      onClick={rememberHere}
                      className="press inline-flex h-12 items-center gap-1.5 rounded-control bg-blue px-4 text-[16px] font-bold text-white shadow-[inset_0_0_0_1.5px_var(--color-ink)]"
                    >
                      로그인하고 장소 고르기
                    </Link>
                  )}
                  <p className="min-w-0 flex-1 basis-[220px] text-[14px] leading-[1.55] text-meta">
                    {user
                      ? "아직 고른 장소가 없어요. 이름으로 찾거나 아래에서 바로 담을 수 있어요."
                      : "Google 계정으로 로그인하면 고른 장소가 저장돼요. 로그인하지 않아도 아래 장소의 행사는 눌러 볼 수 있어요."}
                  </p>
                </div>
              </section>

              <section>
                <h2 className="px-1 text-[17px] font-bold">{view.label}에서 지금 행사가 많은 장소</h2>
                {hotRows === null ? (
                  <div className="mt-3">
                    <Skeleton rows={2} />
                  </div>
                ) : hotRows.length === 0 ? (
                  <p className="mt-2 rounded-card bg-surface px-4 py-4 text-[15px] leading-[1.6] text-meta">
                    이 지역에는 아직 장소별로 모을 만큼 행사가 없어요. 위의 지역 단추에서 다른 지역을 골라 보세요.
                  </p>
                ) : (
                  <ul className="mt-3 grid gap-3 lg:grid-cols-2">
                    {hotRows.map(({ spot, count, lead }) => (
                      <li key={spot.id} className="rounded-card bg-surface p-3.5">
                        <div className="flex items-center gap-2">
                          <h3 className="min-w-0 flex-1 font-print text-[19px] font-extrabold leading-[1.25]">{spot.name}</h3>
                          <span className="shrink-0 rounded-tag bg-butter px-2 py-1 text-[14px] font-bold">진행·예정 {count}건</span>
                        </div>
                        <button type="button" onClick={() => setOpen(lead)} className="mt-2.5 flex w-full items-center gap-3 text-left">
                          <Poster item={lead} className="h-12 w-12" />
                          <span className="min-w-0 flex-1">
                            <span className="line-clamp-1 text-[16px] font-bold">{lead.title}</span>
                            <span className="block text-[14px] text-meta">
                              {mdw(lead.end_date ?? lead.start_date)}까지{isFree(lead) ? " · 무료" : ""}
                            </span>
                          </span>
                        </button>
                        <div className="mt-3 border-t border-line pt-2.5">
                          {user ? (
                            <button
                              type="button"
                              onClick={() => pick(spot.id)}
                              className="inline-flex h-11 items-center gap-1 rounded-control px-3 text-[15px] font-bold shadow-[inset_0_0_0_1.5px_var(--color-ink)]"
                            >
                              <StarSticker size={18} /> 관심 스팟에 담기
                            </button>
                          ) : (
                            <Link
                              href="/me"
                              onClick={rememberHere}
                              className="inline-flex h-11 items-center gap-1 rounded-control px-3 text-[15px] font-bold shadow-[inset_0_0_0_1px_var(--color-input-line)]"
                            >
                              <StarSticker size={18} /> 로그인하고 담기
                            </Link>
                          )}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </div>
          ) : (
            <ul className="grid gap-4 lg:grid-cols-2">
              {cards.map(({ spot, now, next, past, lead, upcoming }) => (
                <li key={spot.id} className="rounded-card bg-surface p-3.5">
                  <div className="flex items-start gap-2">
                    <h2 className="min-w-0 flex-1 font-print text-[22px] font-extrabold leading-[1.2]">{spot.name}</h2>
                    <button
                      type="button"
                      aria-pressed
                      aria-label={`${spot.name}, 관심 스팟 해제`}
                      title="누르면 관심 스팟에서 빠져요"
                      onClick={() => remove(spot.id)}
                      className="inline-flex h-11 shrink-0 items-center gap-1 rounded-control px-2.5 text-[14px] font-bold shadow-[inset_0_0_0_1px_var(--color-input-line)]"
                    >
                      <StarSticker size={18} /> 관심
                    </button>
                  </div>
                  <div className="mt-3 grid grid-cols-3 gap-2">
                    <Count label="진행 중" n={now.length} hot={now.length > 0} />
                    <Count label="예정" n={next.length} />
                    <Count label="최근 종료" n={past.length} />
                  </div>
                  {items === null ? (
                    <span className="bone mt-3 block h-[60px]" />
                  ) : lead ? (
                    <button type="button" onClick={() => setOpen(lead)} className="mt-3 flex w-full items-center gap-3 text-left">
                      <Poster item={lead} className="h-[60px] w-[60px]" />
                      <span className="min-w-0 flex-1">
                        <span className="line-clamp-1 text-[16px] font-bold">{lead.title}</span>
                        <span className="block text-[14px] text-meta">
                          {mdw(lead.end_date)}까지{isFree(lead) ? " · 무료" : ""}
                        </span>
                      </span>
                      {lead.end_date && lead.end_date <= addDays(today, 2) && <Badge tone="now">곧 종료</Badge>}
                    </button>
                  ) : (
                    <p className="mt-3 text-[15px] text-meta">
                      지금 진행 중인 행사는 없어요.
                      {upcoming && (
                        <>
                          {" "}
                          다음은{" "}
                          <button type="button" onClick={() => setOpen(upcoming)} className="font-bold text-ink underline">
                            {upcoming.title}
                          </button>{" "}
                          {mdw(upcoming.start_date)}.
                        </>
                      )}
                    </p>
                  )}
                  {(now.length > 1 || next.length > 0) && (
                    <ul className="mt-3 space-y-1 border-t border-line pt-2">
                      {[...now.filter((it) => it !== lead), ...next].slice(0, 4).map((it) => (
                        <li key={it.id}>
                          <button type="button" onClick={() => setOpen(it)} className="flex w-full items-baseline gap-2 py-1 text-left text-[15px]">
                            <span className="shrink-0 font-print font-bold text-blue-text">{mdw(it.start_date)}</span>
                            <span className="line-clamp-1">{it.title}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              ))}
            </ul>
          )}
          <p className="mt-4 text-[14px] text-meta">
            장소 이름이 행사 제목이나 장소 표기에 글자 그대로 있는 행사만 모읍니다. 누가 어떤 장소를 골랐는지는 다른 사람에게 보이지 않습니다.
          </p>
        </div>
      </div>
      <DetailDrawer item={open} onClose={() => setOpen(null)} />
      {adding && user && <SpotAdd userId={user.id} regions={regions} onClose={() => setAdding(false)} />}
    </div>
  );
}
