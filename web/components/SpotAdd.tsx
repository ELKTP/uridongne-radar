"use client";

import { useEffect, useState } from "react";
import { shortName } from "@/lib/region";
import { refreshPrefs, usePrefs } from "@/lib/relevance";
import { supabase } from "@/lib/supabase";
import Dialog from "./Dialog";
import Icon, { StarSticker } from "./Icon";
import { BTN_LINE, BTN_PRIMARY, ErrorLine, Field } from "./ui";

type Spot = { id: string; name: string; type: string | null; region_id: string };
type Region = { id: string; name: string };
const COLUMNS = "id,name,type,region_id";
const MAX_OPEN = 5; // 확인 중인 제안은 이만큼까지

/** 장소 추가: 이름으로 찾아 관심 스팟에 넣는다. 없으면 새 장소를 제안한다. */
export default function SpotAdd({ userId, regions, onClose, start = "find" }: {
  userId: string; regions: Region[]; onClose: () => void; start?: "find" | "suggest";
}) {
  const prefs = usePrefs();
  const [mode, setMode] = useState(start);
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<Spot[] | null>(null);
  const [fail, setFail] = useState("");
  const regionKey = regions.map((r) => r.id).join(",");
  const picked = new Set((prefs?.spots ?? []).map((s) => s.id));
  const word = query.trim();

  useEffect(() => {
    if (!regionKey) return;
    let alive = true;
    const timer = setTimeout(async () => {
      const clean = word.replace(/[%_,(){}"\\]/g, "");
      let q = supabase().from("spot").select(COLUMNS).eq("status", "active").in("region_id", regionKey.split(","));
      // 찾는 말이 없으면 광장·상권처럼 운영자가 정한 주요 장소를 먼저 보인다.
      // 한꺼번에 넣은 곳(문화시설 kc-, 관광지 ta-, 행사 장소 pl-)은 찾아서 고른다.
      // 이름에 들어 있거나, 별칭과 같은 장소 ('DDP' → 동대문디자인플라자)
      q = clean
        ? q.or(`name.ilike.%${clean}%,aliases.cs.{"${clean}"}`)
        : q.not("id", "like", "kc-%").not("id", "like", "ta-%").not("id", "like", "pl-%");
      const { data, error } = await q.order("name").limit(30);
      if (!alive) return;
      setFound(error ? [] : ((data as Spot[]) ?? []).filter((s) => s.type !== "지역")); // 지역 전체를 가리키는 것은 고르지 않는다
      setFail(error ? "장소를 찾지 못했어요." : "");
    }, 250);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [word, regionKey]);

  async function add(spot: Spot) {
    const { error } = await supabase().from("user_spot").insert({ user_id: userId, spot_id: spot.id });
    setFail(error ? "관심 스팟에 넣지 못했어요." : "");
    if (!error) refreshPrefs();
  }

  const regionName = (id: string) => regions.find((r) => r.id === id)?.name ?? "";

  return (
    <Dialog title="장소 추가" kicker={mode === "find" ? "관심 스팟 · 이름으로 찾기" : "관심 스팟 · 장소 제안하기"} onClose={onClose}>
      {regions.length === 0 ? (
        <p className="text-[16px] leading-[1.6] text-meta">먼저 내 정보에서 거주 지역을 골라 주세요. 고른 지역 안의 장소를 찾을 수 있어요.</p>
      ) : (
        <>
          <div className="relative">
            <input
              data-autofocus
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="장소 이름 (예: 도서관, 미술관, 시장)"
              aria-label="장소 이름으로 찾기"
              className="field pr-12"
            />
            {query && (
              <button type="button" onClick={() => setQuery("")} aria-label="지우기" className="absolute right-0.5 top-0.5 grid h-11 w-11 place-items-center">
                <Icon name="close" size={20} />
              </button>
            )}
          </div>
          {fail && (
            <div className="mt-3">
              <ErrorLine>{fail} 잠시 뒤 다시 눌러 주세요.</ErrorLine>
            </div>
          )}

          {mode === "find" && (
            <>
              <p className="mt-4 text-[15px] font-bold">
                {word ? "찾은 장소" : "주요 장소"} <span className="font-print text-[19px] font-extrabold">{found?.length ?? ""}</span>
                {found && found.length >= 30 && <span className="font-normal text-sub"> · 이름을 더 적으면 좁혀져요</span>}
              </p>
              {found === null ? (
                <div className="mt-2 space-y-2 rounded-card bg-surface p-4">
                  <span className="bone block h-5 w-2/5" />
                  <span className="bone block h-5 w-3/5" />
                </div>
              ) : found.length === 0 ? (
                <p className="mt-2 text-[16px] text-meta">‘{word}’과 맞는 장소가 없어요.</p>
              ) : (
                <ul className="mt-2 divide-y divide-line rounded-card bg-surface px-4">
                  {found.map((s) => (
                    <li key={s.id} className="flex items-center gap-3 py-3">
                      <div className="min-w-0 flex-1">
                        <p className="text-[14px] text-meta">
                          {s.type ?? "장소"}
                          {regions.length > 1 && ` · ${shortName(regionName(s.region_id))}`}
                        </p>
                        <p className="font-print text-[19px] font-extrabold leading-[1.25]">{s.name}</p>
                      </div>
                      {picked.has(s.id) ? (
                        <span className="inline-flex shrink-0 items-center gap-1 text-[15px] font-semibold text-meta">
                          <StarSticker size={18} /> 추가됨
                        </span>
                      ) : (
                        <button type="button" onClick={() => add(s)} aria-label={`${s.name}, 관심 스팟에 추가`} className={`${BTN_LINE} h-11 shrink-0 px-3`}>
                          <Icon name="plus" size={18} /> 추가
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
              <p className="mt-4 text-[15px] text-meta">
                찾는 장소가 없나요?{" "}
                <button type="button" onClick={() => setMode("suggest")} className="font-bold text-blue-text underline">
                  장소 제안하기
                </button>
              </p>
            </>
          )}

          {mode === "suggest" && <Suggest key={word} userId={userId} regions={regions} name={word} onBack={() => setMode("find")} />}
        </>
      )}
    </Dialog>
  );
}

function Suggest({ userId, regions, name: first, onBack }: { userId: string; regions: Region[]; name: string; onBack: () => void }) {
  const [name, setName] = useState(first);
  const [region, setRegion] = useState(regions[0].id);
  const [memo, setMemo] = useState("");
  const [state, setState] = useState<"idle" | "sending" | "done">("idle");
  const [error, setError] = useState("");
  const [nameError, setNameError] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const clean = name.trim().replace(/\s+/g, " ");
    if (clean.length < 2) return setNameError("장소 이름을 두 글자 이상 적어 주세요");
    setNameError("");
    setState("sending");
    const db = supabase();
    const open = await db.from("spot_request").select("id", { count: "exact", head: true }).eq("status", "open");
    if ((open.count ?? 0) >= MAX_OPEN) {
      setState("idle");
      return setError(`검토 중인 제안이 ${MAX_OPEN}건 있어요. 처리된 뒤에 더 보내 주세요.`);
    }
    const { error } = await db
      .from("spot_request")
      .insert({ user_id: userId, region_id: region, name: clean.slice(0, 40), note: memo.trim().slice(0, 200) || null });
    setError(error ? "보내지 못했어요. 잠시 뒤 다시 눌러 주세요." : "");
    setState(error ? "idle" : "done");
  }

  if (state === "done")
    return (
      <div className="mt-4 rounded-card bg-surface p-4">
        <p className="text-[19px] font-bold">제안을 보냈어요</p>
        <p className="mt-1.5 text-[16px] leading-[1.6] text-meta">
          운영자가 확인한 뒤 관심 스팟에 추가해요. 진행 상황은 내 정보의 ‘관심 스팟 제안 내역’에서 볼 수 있어요.
        </p>
        <button type="button" onClick={onBack} className={`mt-4 ${BTN_LINE}`}>
          다른 장소 찾기
        </button>
      </div>
    );

  return (
    <form onSubmit={submit} className="mt-4 space-y-4 rounded-card bg-surface p-4">
      <h3 className="text-[19px] font-bold">장소 제안하기</h3>
      <Field label="이름" error={nameError}>
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={40} className={`field ${nameError ? "field-error" : ""}`} />
      </Field>
      <Field label="지역">
        <select value={region} onChange={(e) => setRegion(e.target.value)} className="field">
          {regions.map((r) => (
            <option key={r.id} value={r.id}>
              {r.name}
            </option>
          ))}
        </select>
      </Field>
      <Field label="위치나 한마디" optional help="주소나 근처의 알려진 곳을 적어 주시면 확인이 빨라요.">
        <input value={memo} onChange={(e) => setMemo(e.target.value)} maxLength={200} className="field" />
      </Field>
      {error && <ErrorLine>{error}</ErrorLine>}
      <button type="submit" disabled={state === "sending"} className={`${BTN_PRIMARY} w-full`}>
        {state === "sending" ? "보내는 중…" : "제안 보내기"}
      </button>
      <p className="text-[14px] leading-[1.5] text-sub">
        광장·공원·시장·상권·문화시설처럼 누구나 갈 수 있는 곳만 받아요. 개인의 집이나 사업장은 받지 않아요.{" "}
        <button type="button" onClick={onBack} className="underline">
          이름으로 다시 찾기
        </button>
      </p>
    </form>
  );
}
