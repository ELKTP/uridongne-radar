"use client";

import type { User } from "@supabase/supabase-js";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { PROVIDER, PROVIDER_LABEL, signIn, signOut, takeConsent, useUser } from "@/lib/auth";
import { formatRange, todayKST } from "@/lib/dates";
import { downloadICS, icsDates } from "@/lib/ics";
import { refreshMe, setRegion, shortName, useRegion } from "@/lib/region";
import { refreshPrefs, usePrefs } from "@/lib/relevance";
import { supabase } from "@/lib/supabase";
import { takeBack, useCard } from "@/lib/card";
import { ITEM_COLUMNS, type Item } from "@/lib/types";
import Dialog from "./Dialog";
import Icon, { StarSticker } from "./Icon";
import ItemCard from "./ItemCard";
import { CalendarHelp, ExportMenu } from "./ItemActions";
import SpotAdd from "./SpotAdd";
import SpotRequests from "./SpotRequests";
import { Badge, BTN_DANGER, BTN_LINE, BTN_QUIET, EmptyBox, ErrorLine, FootLinks, PageHead, Poster, Skeleton, statusOf } from "./ui";

// 프로필에는 관심 spot 과 관심 분야만 받는다 (docs/06 3구간).
const INTERESTS = ["문화", "교육", "독서", "육아", "청년", "건강", "일자리", "팝업"];
const MAX_REGIONS = 5; // 지역마다 탐색 비용이 들어 개수를 둔다 (DB 에도 같은 제한: 0006)
const CARD = "rounded-card bg-surface p-4 lg:p-5";
const H2 = "text-[19px] font-bold";
const SAVE_FAIL = "저장하지 못했어요. 잠시 뒤 다시 눌러 주세요.";

/** Google 표지. 로그인 단추에만 쓴다. */
function GoogleMark() {
  return (
    <svg viewBox="0 0 48 48" width="22" height="22" aria-hidden="true">
      <path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.8 2.4 30.3 0 24 0 14.6 0 6.5 5.4 2.6 13.2l7.9 6.2C12.400 13.700 17.700 9.500 24 9.500z" />
      <path fill="#4285F4" d="M46.100 24.500c0-1.600-.100-3.100-.400-4.500H24v9h12.400c-.500 2.900-2.200 5.300-4.600 7l7.100 5.500c4.200-3.900 7.200-9.600 7.200-17z" />
      <path fill="#FBBC05" d="M10.500 28.600A14.500 14.500 0 0 1 9.700 24c0-1.600.300-3.200.800-4.600l-7.900-6.200A24 24 0 0 0 0 24c0 3.900.900 7.500 2.600 10.800l7.900-6.200z" />
      <path fill="#34A853" d="M24 48c6.500 0 11.900-2.100 15.900-5.800l-7.100-5.500c-2.100 1.400-4.900 2.300-8.800 2.300-6.300 0-11.600-4.200-13.500-10l-7.900 6.200C6.500 42.600 14.600 48 24 48z" />
    </svg>
  );
}

/** 개인정보 수집·이용 동의. 무엇을 받는지 펼쳐 볼 수 있고, 동의해야 단추가 켜진다. */
function Consent({ agreed, onChange }: { agreed: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="text-[14px] leading-[1.6] text-meta">
      <details>
        <summary className="cursor-pointer font-bold text-ink underline">개인정보 수집·이용 안내 보기</summary>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          <li>수집하는 것: 로그인 계정의 식별값과 이메일, 내가 고른 거주 지역·관심 지역·관심 스팟·관심 분야, 찜한 행사, 내가 보낸 새 장소 제안</li>
          <li>쓰는 곳: 내 화면을 맞추는 데 씁니다. 고른 지역과 장소의 ‘이름’은 새 행사를 찾는 검색에 쓰이지만, 누가 골랐는지는 어디에도 보내지 않습니다</li>
          <li>보관: 탈퇴(내 기록 지우기)할 때까지. 지우면 바로 삭제됩니다</li>
          <li>동의하지 않아도 지도·목록·상세 카드는 로그인 없이 볼 수 있습니다</li>
        </ul>
      </details>
      <label className="mt-2 flex min-h-11 items-center gap-2.5 text-[16px] text-ink">
        <input type="checkbox" className="h-5 w-5 accent-blue" checked={agreed} onChange={(e) => onChange(e.target.checked)} />
        <span>위 안내를 읽었고 동의해요</span>
      </label>
    </div>
  );
}

const PERKS: { icon: React.ReactNode; title: string; note: string }[] = [
  { icon: <Icon name="bookmark" size={22} />, title: "가고 싶은 행사 찜", note: "캘린더로 내보낼 수 있어요" },
  { icon: <StarSticker size={24} className="rotate-[8deg]" />, title: "관심 스팟의 새 행사 알기", note: "자주 가는 장소를 골라 둬요" },
  { icon: <Icon name="map" size={22} />, title: "내 지역 여러 곳을 한 번에", note: "거주·관심 지역을 정해요" },
];

function SignedOut() {
  const [agreed, setAgreed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function start() {
    setBusy(true);
    const fail = await signIn();
    setError(fail ?? "");
    if (fail) setBusy(false);
  }
  return (
    <div className="mx-auto w-full max-w-[480px] space-y-3.5 px-4 py-4 lg:py-10">
      <section className={`${CARD} space-y-4`}>
        <div>
          <h2 className="text-[22px] font-extrabold leading-[1.3] tracking-[-0.5px] lg:text-[24px]">로그인하면 찜과 관심 스팟이 남아요</h2>
          <p className="mt-1.5 text-[16px] leading-[1.6] text-meta">우리 동네에서 열리는 행사와 받을 수 있는 혜택을 지도 한 장에 모았어요.</p>
        </div>
        <ul className="space-y-3 border-t border-line pt-4">
          {PERKS.map((p) => (
            <li key={p.title} className="flex items-center gap-3">
              <span className="grid h-11 w-11 shrink-0 place-items-center rounded-control bg-chip">{p.icon}</span>
              <span>
                <span className="block text-[16px] font-bold">{p.title}</span>
                <span className="block text-[14px] text-meta">{p.note}</span>
              </span>
            </li>
          ))}
        </ul>
        <Consent agreed={agreed} onChange={setAgreed} />
        {error && <ErrorLine>{error}</ErrorLine>}
        <button
          type="button"
          disabled={!agreed || busy}
          onClick={start}
          className="press flex h-14 w-full items-center justify-center gap-2.5 rounded-control bg-surface text-[17px] font-bold shadow-[inset_0_0_0_1.5px_var(--color-ink),3px_3px_0_var(--color-ink)]"
        >
          {PROVIDER === "google" && <GoogleMark />}
          {busy ? "로그인 창을 여는 중…" : `${PROVIDER_LABEL}로 시작하기`}
        </button>
        {!agreed && <p className="text-[14px] font-bold leading-[1.6] text-meta">위의 동의에 체크하면 단추가 눌려요.</p>}
        <p className="text-[14px] leading-[1.6] text-sub">계정에서는 이메일 주소와 계정 식별값만 받아요.</p>
      </section>
      <p className="px-1 text-[15px] leading-[1.6] text-meta">로그인하지 않아도 지도·캘린더·지난 행사·혜택은 모두 볼 수 있어요.</p>
      <FootLinks />
    </div>
  );
}

function Account({ user }: { user: User }) {
  const router = useRouter();
  const [ready, setReady] = useState<boolean | null>(null); // 프로필(동의)이 있는가
  const [agreed, setAgreed] = useState(false);
  const [interests, setInterests] = useState<string[]>([]);
  const [saved, setSaved] = useState<Item[]>([]);
  const [open, setOpen] = useCard();
  const [note, setNote] = useState("");
  const [done, setDone] = useState(0); // 저장할 때마다 올라간다. 잠깐 "저장했어요"를 띄운다
  const latest = useRef<string[]>([]); // 빠르게 이어 눌러도 앞의 선택을 덮어쓰지 않도록, 방금 고른 관심 분야
  const [home, setHome] = useState<string | null>(null); // 거주 지역 (profile.home_dong 에 지역 id 로 둔다)
  const [more, setMore] = useState<string[]>([]); // 관심 지역
  const [showPast, setShowPast] = useState(false);
  const [suggest, setSuggest] = useState(false);
  const [asked, setAsked] = useState(0); // 제안을 보내고 닫을 때마다 내역을 다시 읽는다
  const [leaving, setLeaving] = useState(false);
  const view = useRegion();
  const prefs = usePrefs();
  const regions = view.all;

  const load = useCallback(async () => {
    const db = supabase();
    let { data: profile } = await db.from("profile").select("interests,home_dong,regions").eq("user_id", user.id).maybeSingle();
    const consent = takeConsent();
    if (!profile && consent) {
      const made = await db.from("profile").insert({ user_id: user.id, consent_at: consent }).select("interests,home_dong,regions").single();
      profile = made.data;
    }
    setReady(Boolean(profile));
    const back = profile ? takeBack() : null; // 찜하려다 로그인하러 온 사람은 보던 화면으로 돌려보낸다
    if (back) router.replace(back);
    if (!profile) return;
    setInterests(profile.interests ?? []);
    latest.current = profile.interests ?? [];
    setHome(profile.home_dong ?? null);
    setMore((profile.regions as string[]) ?? []);
    const v = await db.from("saved_item").select(`item:item_id(${ITEM_COLUMNS})`);
    const items = ((v.data ?? []) as unknown as { item: Item | null }[]).flatMap((r) => (r.item ? [r.item] : []));
    const key = (i: Item) => i.apply_end ?? i.start_date ?? "9999";
    setSaved(items.sort((a, b) => key(a).localeCompare(key(b))));
  }, [user.id, router]);

  useEffect(() => {
    const timer = setTimeout(load, 0); // 화면을 그린 뒤에 불러온다
    return () => clearTimeout(timer);
  }, [load]);

  async function agree() {
    const { error } = await supabase().from("profile").insert({ user_id: user.id, consent_at: new Date().toISOString() });
    if (error) setNote(SAVE_FAIL);
    else load();
  }

  async function chooseHome(id: string) {
    const { error } = await supabase().from("profile").update({ home_dong: id }).eq("user_id", user.id);
    if (error) return setNote(SAVE_FAIL);
    setHome(id);
    setRegion(id);
    setNote("");
    setDone((n) => n + 1);
    refreshMe();
  }

  async function saveMore(next: string[]) {
    const { error } = await supabase().from("profile").update({ regions: next }).eq("user_id", user.id);
    if (error) return setNote(SAVE_FAIL);
    setMore(next);
    setNote("");
    setDone((n) => n + 1);
    refreshMe();
  }

  async function toggleInterest(name: string) {
    const now = latest.current;
    const next = now.includes(name) ? now.filter((x) => x !== name) : [...now, name];
    latest.current = next;
    setInterests(next);
    const { error } = await supabase().from("profile").update({ interests: next }).eq("user_id", user.id);
    if (error) {
      latest.current = now;
      setInterests(now);
      return setNote(SAVE_FAIL);
    }
    setNote("");
    setDone((n) => n + 1);
    refreshPrefs();
  }

  async function unsave(id: string) {
    const { error } = await supabase().from("saved_item").delete().eq("user_id", user.id).eq("item_id", id);
    if (error) setNote("찜을 풀지 못했어요. 잠시 뒤 다시 눌러 주세요.");
    else setSaved(saved.filter((i) => i.id !== id));
  }

  async function leave() {
    const db = supabase();
    await db.from("user_spot").delete().eq("user_id", user.id);
    await db.from("saved_item").delete().eq("user_id", user.id);
    await db.from("spot_request").delete().eq("user_id", user.id);
    await db.from("profile").delete().eq("user_id", user.id);
    await signOut();
  }

  if (open) return <ItemCard item={open} onBack={() => setOpen(null)} />;
  if (ready === null)
    return (
      <div className="mx-auto max-w-[720px] px-4 py-4">
        <Skeleton />
      </div>
    );
  if (!ready)
    return (
      <div className="mx-auto w-full max-w-[480px] space-y-3.5 px-4 py-4 lg:py-10">
        <section className={`${CARD} space-y-4`}>
          <h2 className="text-[22px] font-extrabold leading-[1.3]">시작하기 전에 동의가 필요해요</h2>
          <Consent agreed={agreed} onChange={setAgreed} />
          {note && <ErrorLine>{note}</ErrorLine>}
          <button type="button" disabled={!agreed} onClick={agree} className={`${BTN_LINE} h-[52px] w-full`}>
            동의하고 시작
          </button>
        </section>
        <button type="button" onClick={signOut} className={BTN_QUIET}>
          동의하지 않고 로그아웃
        </button>
      </div>
    );

  const today = todayKST();
  const isOver = (i: Item) => (i.end_date ?? i.start_date ?? i.apply_end ?? today) < today;
  const coming = saved.filter((i) => !isOver(i));
  const past = saved.filter(isOver).reverse(); // 최근에 끝난 것부터
  const withDates = coming.filter((i) => icsDates(i));
  const homeRegion = regions.find((r) => r.id === home);
  const addable = regions.filter((r) => r.id !== home && !more.includes(r.id));
  const full = more.length >= MAX_REGIONS;
  const name = (user.email ?? "").split("@")[0] || "내 계정";
  const myRegions = view.mine.flatMap((id) => regions.filter((r) => r.id === id)); // 거주 지역이 맨 앞

  const row = (i: Item, over: boolean) => {
    const status = statusOf(i);
    return (
      <li key={i.id} className="flex gap-3 py-3.5">
        <Poster item={i} past={over} className="h-14 w-14" />
        <div className="min-w-0 flex-1">
          <div className="flex items-start gap-2">
            <button type="button" onClick={() => setOpen(i)} className="min-w-0 flex-1 text-left text-[16px] font-bold leading-[1.35]">
              {i.title}
            </button>
            {status && <Badge tone={status.tone}>{status.label}</Badge>}
          </div>
          <p className="mt-0.5 text-[14px] text-meta">
            {[formatRange(i.start_date, i.end_date) || "기간 확인되지 않음", i.place?.name ?? i.place_text].filter(Boolean).join(" · ")}
            {i.apply_end && ` · 신청 마감 ${formatRange(i.apply_end, i.apply_end)}`}
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            {!over && <ExportMenu item={i} />}
            <button type="button" onClick={() => unsave(i.id)} aria-label={`${i.title}, 찜 해제`} className="inline-flex h-11 items-center px-2 text-[15px] text-meta underline">
              찜 해제
            </button>
          </div>
        </div>
      </li>
    );
  };

  return (
    <div className="mx-auto max-w-[1200px] px-4 py-4 lg:px-8 lg:py-6">
      {note && (
        <div className="mb-3">
          <ErrorLine>{note}</ErrorLine>
        </div>
      )}
      {done > 0 && (
        <p
          key={done}
          role="status"
          className="saved-toast pointer-events-none fixed bottom-24 left-1/2 z-30 rounded-control bg-ink px-4 py-2.5 text-[15px] font-bold text-surface lg:bottom-8"
        >
          저장했어요
        </p>
      )}
      <div className="grid gap-3 lg:grid-cols-[5fr_7fr] lg:items-start lg:gap-4">
        <div className="space-y-3 lg:space-y-4">
          <section className={`${CARD} flex items-center gap-3`}>
            <span aria-hidden="true" className="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-blue-soft font-print text-[20px] font-extrabold text-blue-text shadow-[inset_0_0_0_1.5px_var(--color-ink)]">
              {name[0]}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-[17px] font-bold">{name}</p>
              <p className="text-[14px] text-meta">{PROVIDER_LABEL} 계정으로 로그인</p>
            </div>
            <button type="button" onClick={signOut} className={`${BTN_QUIET} h-11 shrink-0`}>
              로그아웃
            </button>
          </section>

          <section className={`${CARD} ${home ? "" : "shadow-[inset_0_0_0_1.5px_var(--color-ink)]"}`} id="regions">
            <h2 className={H2}>지역</h2>
            <label className="mt-3 block">
              <span className="mb-1.5 block text-[15px] font-bold">거주 지역</span>
              <select aria-label="거주 지역" value={home ?? ""} onChange={(e) => e.target.value && chooseHome(e.target.value)} className="field">
                <option value="">지역 선택</option>
                {regions.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                    {r.status === "pilot" ? " (시범 지역)" : ""}
                  </option>
                ))}
              </select>
            </label>
            <p className="mt-1.5 text-[14px] leading-[1.5] text-sub">
              {!home
                ? "먼저 사는 곳을 골라 주세요. 고르면 바로 그 지역의 행사와 혜택이 열려요."
                : homeRegion?.status === "building"
                  ? `${shortName(homeRegion.name)}는 지금 공공기관이 등록한 행사·혜택만 보여요. 게시판 수집과 민간 행사 탐색은 준비 중이에요.`
                  : homeRegion?.status === "waiting"
                    ? `${shortName(homeRegion.name)}는 지금 혜택 정보만 보여요. 행사 정보는 준비 중이에요.`
                    : "지도와 혜택의 ‘내 지역’ 범위에 쓰여요."}
            </p>

            {home && (
              <div className="mt-4 border-t border-line pt-4">
                <p className="flex items-baseline text-[15px] font-bold">
                  관심 지역
                  <span className="ml-auto font-normal text-sub">
                    <span className="font-print text-[19px] font-extrabold text-ink">{more.length}</span> / {MAX_REGIONS}곳
                  </span>
                </p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {more.map((id) => (
                    <span key={id} className="inline-flex h-11 items-center rounded-control bg-chip pl-3.5 text-[16px] font-bold">
                      {regions.find((r) => r.id === id)?.name ?? id}
                      <button
                        type="button"
                        aria-label={`${regions.find((r) => r.id === id)?.name ?? id}, 관심 지역에서 빼기`}
                        onClick={() => saveMore(more.filter((x) => x !== id))}
                        className="grid h-11 w-10 place-items-center"
                      >
                        <Icon name="close" size={16} />
                      </button>
                    </span>
                  ))}
                  <span className="relative inline-flex">
                    <span
                      aria-hidden="true"
                      aria-disabled={full || undefined}
                      className="inline-flex h-11 items-center gap-1.5 rounded-control border-[1.5px] border-dashed border-ink bg-surface px-3.5 text-[16px] font-bold"
                    >
                      <Icon name="plus" size={18} /> 지역 추가
                    </span>
                    {/* 고르는 목록은 브라우저의 것을 쓴다: 보이는 단추 위에 투명하게 겹쳐 둔다 */}
                    <select
                      aria-label="관심 지역 추가"
                      value=""
                      disabled={full}
                      onChange={(e) => e.target.value && saveMore([...more, e.target.value])}
                      className="absolute inset-0 cursor-pointer opacity-0"
                    >
                      <option value="">지역 추가</option>
                      {addable.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.name}
                        </option>
                      ))}
                    </select>
                  </span>
                </div>
                <p className="mt-2 text-[14px] leading-[1.5] text-sub">
                  머리글의 지역 선택에 함께 나와요. {MAX_REGIONS}곳까지 넣을 수 있어요.
                  {full && " 지금 다 찼어요. 하나를 빼면 다시 넣을 수 있어요."}
                </p>
              </div>
            )}
          </section>

          <section className={CARD}>
            <div className="flex items-baseline gap-2">
              <h2 className={H2}>관심 분야</h2>
              <span className="ml-auto text-[14px] text-sub">여러 개 고를 수 있어요</span>
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              {INTERESTS.map((n) => {
                const on = interests.includes(n);
                return (
                  <button
                    key={n}
                    type="button"
                    aria-pressed={on}
                    onClick={() => toggleInterest(n)}
                    className={`inline-flex h-11 items-center gap-1 rounded-control px-3.5 text-[16px] font-bold ${on ? "bg-ink text-white" : "bg-chip text-ink"}`}
                  >
                    {on && <Icon name="check" size={16} />}
                    {n}
                  </button>
                );
              })}
            </div>
            <p className="mt-2 text-[14px] leading-[1.5] text-sub">
              상세 화면의 ‘나와의 관련’ 줄에 쓰이고, 맞는 행사는 목록 위쪽에 먼저 보여요. 다른 행사가 숨겨지지는 않아요.
            </p>
          </section>
        </div>

        <div className="space-y-3 lg:space-y-4">
          <section className={CARD}>
            <div className="flex items-baseline gap-2">
              <h2 className={H2}>찜한 행사</h2>
              <Link href="/calendar" className="ml-auto text-[15px] font-bold text-blue-text underline">
                캘린더에서 보기
              </Link>
            </div>
            {saved.length === 0 ? (
              <div className="mt-3">
                <EmptyBox
                  icon={<Icon name="bookmark" />}
                  title="아직 찜한 행사가 없어요"
                  action={
                    <Link href="/" className={BTN_LINE}>
                      지도에서 찾아보기
                    </Link>
                  }
                >
                  행사 상세에서 ‘찜’을 누르면 여기에 모여요.
                </EmptyBox>
              </div>
            ) : (
              <>
                <p className="mt-2 text-[15px] font-bold">
                  진행·예정 <span className="font-print text-[19px] font-extrabold">{coming.length}</span>
                </p>
                {coming.length === 0 ? (
                  <p className="mt-1 text-[15px] text-meta">다가오는 행사가 없어요.</p>
                ) : (
                  <ul className="divide-y divide-line">{coming.map((i) => row(i, false))}</ul>
                )}
                {withDates.length > 1 && (
                  <div className="mt-1">
                    <button type="button" onClick={() => downloadICS(withDates, "radar-saved")} className={BTN_QUIET}>
                      <Icon name="download" size={20} /> {withDates.length}건을 한 파일(.ics)로 받기
                    </button>
                    <CalendarHelp />
                  </div>
                )}
                {past.length > 0 && (
                  <>
                    <button
                      type="button"
                      aria-expanded={showPast}
                      onClick={() => setShowPast(!showPast)}
                      className="mt-3 flex h-12 w-full items-center rounded-control bg-chip px-3.5 text-[16px] font-bold"
                    >
                      지난 것 <span className="ml-1.5 font-print text-[19px] font-extrabold">{past.length}</span>
                      <span className="ml-auto inline-flex items-center gap-1 text-[15px] font-semibold text-meta">
                        {showPast ? "접기" : "펼치기"} <Icon name="chevron" size={18} className={showPast ? "rotate-180" : ""} />
                      </span>
                    </button>
                    {showPast && <ul className="divide-y divide-line">{past.map((i) => row(i, true))}</ul>}
                  </>
                )}
              </>
            )}
          </section>

          <section className={CARD}>
            <div className="flex items-baseline gap-2">
              <h2 className={H2}>관심 스팟 제안 내역</h2>
              <button type="button" onClick={() => setSuggest(true)} className="ml-auto text-[15px] font-bold text-blue-text underline">
                장소 제안하기
              </button>
            </div>
            <p className="mt-1 text-[14px] text-sub">
              지금 고른 관심 스팟은 {prefs?.spots.length ?? 0}곳이에요.{" "}
              <Link href="/spots" className="underline">
                관심 스팟에서 보기
              </Link>
            </p>
            <SpotRequests regions={regions} reload={asked} />
          </section>

          <section className="rounded-card border-[1.5px] border-danger bg-surface p-4 lg:p-5">
            <h2 className={`${H2} flex items-center gap-2 text-danger`}>
              <Icon name="alert" /> 내 기록 지우기
            </h2>
            <p className="mt-2 text-[16px] leading-[1.6]">
              찜한 행사, 관심 스팟, 제안 내역, 지역·관심 설정이 모두 지워지고 로그아웃돼요. 되돌릴 수 없어요.
            </p>
            <p className="mt-1 text-[14px] leading-[1.5] text-sub">로그인 계정 정보까지 지우려면 제보·신고로 요청해 주세요.</p>
            <button type="button" onClick={() => setLeaving(true)} className={`mt-3 ${BTN_DANGER}`}>
              내 기록 모두 지우기
            </button>
          </section>
        </div>
      </div>
      <div className="mt-3">
        <FootLinks />
      </div>

      {suggest && (
        <SpotAdd
          userId={user.id}
          regions={myRegions}
          start="suggest"
          onClose={() => {
            setSuggest(false);
            setAsked((n) => n + 1);
          }}
        />
      )}
      {leaving && (
        <Dialog small title="내 기록을 모두 지울까요?" onClose={() => setLeaving(false)}>
          <p className="mt-2 text-[16px] leading-[1.6] text-meta">
            찜한 행사 {saved.length}건, 관심 스팟 {prefs?.spots.length ?? 0}곳, 제안 내역과 설정이 지워져요. 되돌릴 수 없어요.
          </p>
          <div className="mt-4 grid grid-cols-2 gap-2">
            <button type="button" data-autofocus onClick={() => setLeaving(false)} className={BTN_LINE}>
              그만두기
            </button>
            <button type="button" onClick={leave} className="inline-flex h-12 items-center justify-center rounded-control bg-danger text-[16px] font-bold text-white shadow-[inset_0_0_0_1.5px_var(--color-ink)]">
              모두 지우기
            </button>
          </div>
        </Dialog>
      )}
    </div>
  );
}

export default function MyPage() {
  const user = useUser();
  return (
    <div className="flex h-full flex-col">
      <PageHead title="내 정보" />
      <div className="min-h-0 flex-1 overflow-y-auto">
        {user === undefined ? (
          <div className="mx-auto max-w-[720px] px-4 py-4">
            <Skeleton />
          </div>
        ) : user ? (
          <Account user={user} />
        ) : (
          <SignedOut />
        )}
      </div>
    </div>
  );
}
