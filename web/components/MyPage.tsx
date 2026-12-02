"use client";

import type { User } from "@supabase/supabase-js";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { PROVIDER_LABEL, signIn, signOut, takeConsent, useUser } from "@/lib/auth";
import { daysLeft, formatRange, todayKST } from "@/lib/dates";
import { downloadICS, icsDates } from "@/lib/ics";
import { refreshMe, setRegion, shortName, useRegion } from "@/lib/region";
import { refreshPrefs } from "@/lib/relevance";
import { supabase } from "@/lib/supabase";
import { ITEM_COLUMNS, type Item } from "@/lib/types";
import ItemCard from "./ItemCard";
import { CalendarHelp } from "./ItemActions";
import SpotRequests from "./SpotRequests";

// 프로필에는 관심 spot 과 관심 분야만 받는다 (docs/06 3구간).
const INTERESTS = ["문화", "교육", "독서", "육아", "청년", "건강", "일자리", "팝업"];
const BUTTON = "rounded-md border border-line bg-surface px-3 py-2 text-sm";
const PRIMARY = "rounded-md bg-ink px-4 py-2 text-sm font-semibold text-white disabled:opacity-40";

type Spot = { id: string; name: string; type: string | null };

function Consent({ onAgree, label }: { onAgree: () => void; label: string }) {
  const [agreed, setAgreed] = useState(false);
  return (
    <section className="rounded-lg border border-line bg-paper p-4 text-sm leading-relaxed">
      <h2 className="font-bold">개인정보 수집·이용 동의</h2>
      <ul className="mt-2 list-disc space-y-1 pl-5">
        <li>수집하는 것: 로그인 계정의 식별값과 이메일, 내가 고른 관심 장소·관심 분야, 저장한 항목</li>
        <li>쓰는 곳: 저장 목록과 관심 장소 설정을 보여 주는 데에만 씁니다. 외부에 보내지 않습니다</li>
        <li>보관: 탈퇴(내 기록 지우기)할 때까지. 지우면 바로 삭제됩니다</li>
        <li>동의하지 않아도 지도·목록·상세 카드는 로그인 없이 볼 수 있습니다</li>
      </ul>
      <label className="mt-3 flex items-start gap-2">
        <input type="checkbox" className="mt-1" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
        <span>위 내용을 읽었고 동의합니다.</span>
      </label>
      <button type="button" disabled={!agreed} onClick={onAgree} className={`mt-3 ${PRIMARY}`}>
        {label}
      </button>
    </section>
  );
}

function Account({ user }: { user: User }) {
  const [ready, setReady] = useState<boolean | null>(null); // 프로필(동의)이 있는가
  const [interests, setInterests] = useState<string[]>([]);
  const [spots, setSpots] = useState<Spot[]>([]);
  const [mine, setMine] = useState<Set<string>>(new Set());
  const [saved, setSaved] = useState<Item[]>([]);
  const [open, setOpen] = useState<Item | null>(null);
  const [note, setNote] = useState("");
  const [home, setHome] = useState<string | null>(null); // 거주 지역 (profile.home_dong 에 지역 id 로 둔다)
  const [more, setMore] = useState<string[] | null>(null); // 관심 지역. null 이면 아직 쓸 수 없음(0003 적용 전)
  const view = useRegion();
  const regions = view.all;
  const mineKey = view.mine.join(",");

  const load = useCallback(async () => {
    const db = supabase();
    let { data: profile } = await db.from("profile").select("interests,home_dong").eq("user_id", user.id).maybeSingle();
    const consent = takeConsent();
    if (!profile && consent) {
      const made = await db.from("profile").insert({ user_id: user.id, consent_at: consent }).select("interests,home_dong").single();
      profile = made.data;
    }
    setReady(Boolean(profile));
    if (!profile) return;
    setInterests(profile.interests ?? []);
    setHome(profile.home_dong ?? null);
    const extra = await db.from("profile").select("regions").eq("user_id", user.id).maybeSingle();
    setMore(extra.error ? null : ((extra.data?.regions as string[]) ?? []));
    const [s, u, v] = await Promise.all([
      db.from("spot").select("id,name,type").in("region_id", mineKey ? mineKey.split(",") : ["-"]).order("name"),
      db.from("user_spot").select("spot_id"),
      db.from("saved_item").select(`item:item_id(${ITEM_COLUMNS})`),
    ]);
    setSpots((s.data as Spot[]) ?? []);
    setMine(new Set((u.data ?? []).map((r) => r.spot_id as string)));
    const items = ((v.data ?? []) as unknown as { item: Item | null }[]).flatMap((r) => (r.item ? [r.item] : []));
    const key = (i: Item) => i.apply_end ?? i.start_date ?? "9999";
    setSaved(items.sort((a, b) => key(a).localeCompare(key(b))));
  }, [user.id, mineKey]);

  useEffect(() => {
    const timer = setTimeout(load, 0); // 화면을 그린 뒤에 불러온다
    return () => clearTimeout(timer);
  }, [load]);

  async function agree() {
    const { error } = await supabase().from("profile").insert({ user_id: user.id, consent_at: new Date().toISOString() });
    if (error) setNote("저장하지 못했습니다. 잠시 뒤 다시 눌러 주세요.");
    else load();
  }

  async function chooseHome(id: string) {
    const { error } = await supabase().from("profile").update({ home_dong: id }).eq("user_id", user.id);
    if (error) return setNote("저장하지 못했습니다. 잠시 뒤 다시 눌러 주세요.");
    setHome(id);
    setRegion(id);
    setNote("");
    refreshMe();
  }

  async function saveMore(next: string[]) {
    const { error } = await supabase().from("profile").update({ regions: next }).eq("user_id", user.id);
    if (error) return setNote("저장하지 못했습니다. 잠시 뒤 다시 눌러 주세요.");
    setMore(next);
    setNote("");
    refreshMe();
  }

  async function toggleSpot(id: string) {
    const table = supabase().from("user_spot");
    const on = mine.has(id);
    const { error } = on
      ? await table.delete().eq("user_id", user.id).eq("spot_id", id)
      : await table.insert({ user_id: user.id, spot_id: id });
    if (error) return setNote("저장하지 못했습니다. 잠시 뒤 다시 눌러 주세요.");
    const next = new Set(mine);
    if (on) next.delete(id);
    else next.add(id);
    setMine(next);
    setNote("");
    refreshPrefs();
  }

  async function toggleInterest(name: string) {
    const next = interests.includes(name) ? interests.filter((x) => x !== name) : [...interests, name];
    const { error } = await supabase().from("profile").update({ interests: next }).eq("user_id", user.id);
    if (error) return setNote("저장하지 못했습니다. 잠시 뒤 다시 눌러 주세요.");
    setInterests(next);
    setNote("");
    refreshPrefs();
  }

  async function unsave(id: string) {
    const { error } = await supabase().from("saved_item").delete().eq("user_id", user.id).eq("item_id", id);
    if (!error) setSaved(saved.filter((i) => i.id !== id));
  }

  async function leave() {
    if (!window.confirm("관심 장소, 관심 분야, 저장한 항목을 모두 지우고 로그아웃합니다. 계속할까요?")) return;
    const db = supabase();
    await db.from("user_spot").delete().eq("user_id", user.id);
    await db.from("saved_item").delete().eq("user_id", user.id);
    await db.from("profile").delete().eq("user_id", user.id);
    await signOut();
  }

  if (open) return <ItemCard item={open} onBack={() => setOpen(null)} />;
  if (ready === null) return <p className="p-6 text-sm text-muted">불러오는 중…</p>;
  if (!ready)
    return (
      <div className="mx-auto max-w-2xl space-y-4 px-4 py-6">
        <h1 className="text-xl font-bold">내 정보</h1>
        <Consent onAgree={agree} label="동의하고 시작" />
        {note && <p className="text-sm text-warn">{note}</p>}
        <button type="button" onClick={signOut} className={BUTTON}>
          동의하지 않고 로그아웃
        </button>
      </div>
    );

  const today = todayKST();
  const isOver = (i: Item) => (i.end_date ?? i.start_date ?? i.apply_end ?? today) < today;
  const coming = saved.filter((i) => !isOver(i));
  const past = saved.filter(isOver).reverse(); // 최근에 끝난 것부터
  const withDates = coming.filter((i) => icsDates(i));
  const row = (i: Item) => {
    const applyOpen = i.apply_end && i.apply_end >= today ? i.apply_end : null;
    const started = i.start_date && i.start_date <= today;
    const due = applyOpen ?? (started ? null : i.start_date);
    const left = due ? daysLeft(due) : null;
    return (
      <li key={i.id} className="flex items-start gap-2 py-3">
        <button type="button" onClick={() => setOpen(i)} className="min-w-0 flex-1 text-left">
          <span className="block font-semibold">{i.title}</span>
          <span className="block text-muted">
            {formatRange(i.start_date, i.end_date) || "기간 확인되지 않음"}
            {i.apply_end && ` · 신청 마감 ${formatRange(i.apply_end, i.apply_end)}`}
          </span>
        </button>
        {isOver(i) ? (
          <span className="shrink-0 text-muted">지남</span>
        ) : left !== null && left <= 7 ? (
          <span className="shrink-0 rounded border border-ink px-1.5 font-semibold">
            {applyOpen ? "신청 마감 " : "시작 "}
            {left === 0 ? "오늘" : `D-${left}`}
          </span>
        ) : (
          started && <span className="shrink-0 text-muted">진행 중</span>
        )}
        <button type="button" onClick={() => unsave(i.id)} className="shrink-0 text-muted underline">
          해제
        </button>
      </li>
    );
  };
  return (
    <div className="mx-auto max-w-2xl space-y-8 px-4 py-6 text-sm">
      <div className="flex items-center gap-3">
        <h1 className="text-xl font-bold">내 정보</h1>
        <span className="ml-auto truncate text-muted">{user.email}</span>
        <button type="button" onClick={signOut} className={BUTTON}>
          로그아웃
        </button>
      </div>
      {note && <p className="text-warn">{note}</p>}

      <section className={home ? "" : "rounded-lg border-2 border-ink bg-paper p-4"}>
        <h2 className="text-base font-bold">거주 지역</h2>
        <p className="mt-1 text-muted">
          {home
            ? "지도와 혜택이 이 지역 기준으로 열립니다. 다른 지역도 보려면 아래 ‘관심 지역’에 더하세요."
            : "먼저 사는 곳을 골라 주세요. 고르면 바로 그 지역의 행사와 혜택이 열립니다."}
        </p>
        <select
          aria-label="거주 지역"
          value={home ?? ""}
          onChange={(e) => e.target.value && chooseHome(e.target.value)}
          className="mt-2 rounded-md border border-line bg-surface px-3 py-2"
        >
          <option value="">지역 선택</option>
          {regions.map((r) => (
            <option key={r.id} value={r.id}>
              {r.name}
              {r.status === "pilot" ? " (시범 지역)" : ""}
            </option>
          ))}
        </select>
        {home && regions.find((r) => r.id === home)?.status === "building" && (
          <p className="mt-2 text-muted">
            {shortName(regions.find((r) => r.id === home)?.name ?? "")}는 지금 공공기관이 등록한 행사·혜택만 보입니다.
            게시판 수집과 민간 행사 탐색은 준비 중입니다.
          </p>
        )}
        {home && regions.find((r) => r.id === home)?.status === "waiting" && (
          <p className="mt-2 text-muted">
            {shortName(regions.find((r) => r.id === home)?.name ?? "")}는 지금 혜택 정보만 보입니다. 행사 정보는 준비 중입니다.
          </p>
        )}
        {home && (
          <p className="mt-2">
            <Link href="/" className="underline">
              지도에서 보기 →
            </Link>
          </p>
        )}
      </section>

      {home && (
        <section>
          <h2 className="text-base font-bold">관심 지역</h2>
          <p className="mt-1 text-muted">
            직장이나 자주 가는 곳처럼 더 보고 싶은 지역을 더합니다. 위쪽 메뉴에서 지역을 바꾸거나 ‘내 지역 모두’로 한꺼번에 볼 수 있습니다.
          </p>
          {more === null ? (
            <p className="mt-2 text-muted">관심 지역 추가는 준비 중입니다.</p>
          ) : (
            <>
              <div className="mt-3 flex flex-wrap gap-2">
                {more.map((id) => (
                  <span key={id} className="flex items-center gap-1 rounded-full border border-ink bg-ink px-3 py-1.5 font-semibold text-white">
                    {regions.find((r) => r.id === id)?.name ?? id}
                    <button type="button" aria-label="관심 지역에서 빼기" onClick={() => saveMore(more.filter((x) => x !== id))}>
                      ×
                    </button>
                  </span>
                ))}
              </div>
              <select
                aria-label="관심 지역 추가"
                value=""
                onChange={(e) => e.target.value && saveMore([...more, e.target.value])}
                className="mt-2 rounded-md border border-line bg-surface px-3 py-2"
              >
                <option value="">＋ 지역 추가</option>
                {regions
                  .filter((r) => r.id !== home && !more.includes(r.id))
                  .map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name}
                    </option>
                  ))}
              </select>
            </>
          )}
        </section>
      )}

      <section>
        <h2 className="text-base font-bold">저장한 항목</h2>
        <h3 className="mt-3 font-bold">진행 중·예정 ({coming.length})</h3>
        <p className="mt-1 text-muted">신청 마감이나 시작일이 가까운 순서입니다.</p>
        {coming.length === 0 ? (
          <p className="mt-3 text-muted">
            {saved.length === 0
              ? "아직 저장한 항목이 없습니다. 상세 카드에서 ‘저장’을 누르세요."
              : "다가오는 항목이 없습니다."}
          </p>
        ) : (
          <ul className="mt-2 divide-y divide-line border-y border-line">{coming.map(row)}</ul>
        )}
        {withDates.length > 0 && (
          <>
            <button type="button" onClick={() => downloadICS(withDates, "radar-saved")} className={`mt-3 ${BUTTON}`}>
              진행 중·예정 {withDates.length}건을 캘린더 파일(.ics)로 받기
            </button>
            <CalendarHelp />
          </>
        )}
        {past.length > 0 && (
          <details className="mt-5">
            <summary className="cursor-pointer font-bold">지난 항목 ({past.length})</summary>
            <ul className="mt-2 divide-y divide-line border-y border-line text-muted">{past.map(row)}</ul>
          </details>
        )}
      </section>

      <section>
        <h2 className="text-base font-bold">관심 장소</h2>
        <p className="mt-1 text-muted">
          고른 장소는 새 행사를 찾는 탐색 대상에 반영됩니다. 누가 등록했는지는 공개하지 않습니다.
        </p>
        {spots.length === 0 && (
          <p className="mt-3 text-muted">이 지역에는 아직 등록된 관심 장소가 없습니다. 아래에서 새 장소를 제안할 수 있습니다.</p>
        )}
        <div className="mt-3 flex flex-wrap gap-2">
          {spots.map((s) => (
            <button
              key={s.id}
              type="button"
              aria-pressed={mine.has(s.id)}
              onClick={() => toggleSpot(s.id)}
              className={`rounded-full border px-3 py-1.5 ${
                mine.has(s.id) ? "border-ink bg-ink font-semibold text-white" : "border-line bg-surface"
              }`}
            >
              {mine.has(s.id) ? "✓ " : ""}
              {s.name}
            </button>
          ))}
        </div>
        <SpotRequests userId={user.id} regions={regions.filter((r) => view.mine.includes(r.id))} />
      </section>

      <section>
        <h2 className="text-base font-bold">관심 분야</h2>
        <div className="mt-3 flex flex-wrap gap-2">
          {INTERESTS.map((name) => (
            <button
              key={name}
              type="button"
              aria-pressed={interests.includes(name)}
              onClick={() => toggleInterest(name)}
              className={`rounded-full border px-3 py-1.5 ${
                interests.includes(name) ? "border-ink bg-ink font-semibold text-white" : "border-line bg-surface"
              }`}
            >
              {interests.includes(name) ? "✓ " : ""}
              {name}
            </button>
          ))}
        </div>
        <p className="mt-2 text-muted">관심 장소나 관심 분야와 맞는 항목은 목록 위쪽에 ★ 표시와 함께 먼저 보입니다. 다른 항목이 숨겨지지는 않습니다.</p>
      </section>

      <section className="border-t border-line pt-4">
        <button type="button" onClick={leave} className="text-muted underline">
          내 기록 모두 지우기 (탈퇴)
        </button>
        <p className="mt-1 text-muted">
          관심 장소·관심 분야·저장한 항목이 바로 삭제됩니다. 로그인 계정 정보까지 지우려면 제보·신고로 요청해 주세요.
        </p>
      </section>
    </div>
  );
}

export default function MyPage() {
  const user = useUser();
  const [error, setError] = useState("");
  if (user === undefined) return <p className="p-6 text-sm text-muted">불러오는 중…</p>;
  if (user)
    return (
      <div className="h-full overflow-y-auto">
        <Account user={user} />
      </div>
    );
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-2xl space-y-4 px-4 py-6">
        <h1 className="text-xl font-bold">로그인</h1>
        <p className="text-sm leading-relaxed">
          로그인하면 항목을 저장하고, 관심 장소와 관심 분야를 정해 둘 수 있습니다. 지도·목록·상세 카드와 캘린더
          파일 받기는 로그인 없이 쓸 수 있습니다.
        </p>
        <Consent
          label={`동의하고 ${PROVIDER_LABEL} 계정으로 로그인`}
          onAgree={async () => setError((await signIn()) ?? "")}
        />
        {error && <p className="text-sm text-warn">{error}</p>}
      </div>
    </div>
  );
}
