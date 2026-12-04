"use client";

import { useCallback, useEffect, useState } from "react";
import { refreshPrefs } from "@/lib/relevance";
import { supabase } from "@/lib/supabase";

type Spot = { id: string; name: string; type: string | null; region_id: string };
const COLUMNS = "id,name,type,region_id";
const CHIP = "rounded-full border px-3 py-1.5";

/** 관심 장소 고르기. 장소가 수천 곳이라 이름으로 찾아 고른다. 고른 장소는 위에 모아 보인다. */
export default function SpotPicker({
  userId,
  regions,
}: {
  userId: string;
  regions: { id: string; name: string }[];
}) {
  const [mine, setMine] = useState<Spot[]>([]);
  const [found, setFound] = useState<Spot[]>([]);
  const [query, setQuery] = useState("");
  const [note, setNote] = useState("");
  const regionKey = regions.map((r) => r.id).join(",");

  const loadMine = useCallback(async () => {
    const { data } = await supabase().from("user_spot").select(`spot:spot_id(${COLUMNS})`);
    setMine(((data ?? []) as unknown as { spot: Spot | null }[]).flatMap((r) => (r.spot ? [r.spot] : [])));
  }, []);

  useEffect(() => {
    const timer = setTimeout(loadMine, 0);
    return () => clearTimeout(timer);
  }, [loadMine]);

  useEffect(() => {
    if (!regionKey) return;
    let alive = true;
    const timer = setTimeout(async () => {
      const word = query.trim().replace(/[%_,()]/g, "");
      let q = supabase().from("spot").select(COLUMNS).in("region_id", regionKey.split(","));
      // 찾는 말이 없으면 광장·상권처럼 운영자가 정한 주요 장소를 먼저 보인다. 문화시설 목록(kc-)은 찾아서 고른다.
      q = word ? q.ilike("name", `%${word}%`) : q.not("id", "like", "kc-%");
      const { data } = await q.order("name").limit(40);
      if (alive) setFound((data as Spot[]) ?? []);
    }, 250);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [query, regionKey]);

  async function toggle(spot: Spot) {
    const table = supabase().from("user_spot");
    const on = mine.some((s) => s.id === spot.id);
    const { error } = on
      ? await table.delete().eq("user_id", userId).eq("spot_id", spot.id)
      : await table.insert({ user_id: userId, spot_id: spot.id });
    if (error) return setNote("저장하지 못했습니다. 잠시 뒤 다시 눌러 주세요.");
    setMine(on ? mine.filter((s) => s.id !== spot.id) : [...mine, spot]);
    setNote("");
    refreshPrefs();
  }

  const regionName = (id: string) => regions.find((r) => r.id === id)?.name.replace(/^(서울|경기|인천) /, "") ?? "";
  const picked = new Set(mine.map((s) => s.id));
  const label = (s: Spot) => `${s.name}${regions.length > 1 ? ` · ${regionName(s.region_id)}` : ""}`;

  return (
    <div className="mt-3">
      {mine.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {mine.map((s) => (
            <button key={s.id} type="button" aria-pressed onClick={() => toggle(s)} className={`${CHIP} border-ink bg-ink font-semibold text-white`}>
              ✓ {s.name}
            </button>
          ))}
        </div>
      )}
      <input
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="장소 이름으로 찾기 (예: 국립극장, 도서관, 미술관)"
        aria-label="관심 장소 찾기"
        className="mt-3 w-full rounded-md border border-line bg-surface px-3 py-2"
      />
      <div className="mt-2 flex flex-wrap gap-2">
        {found
          .filter((s) => !picked.has(s.id))
          .map((s) => (
            <button key={s.id} type="button" aria-pressed={false} onClick={() => toggle(s)} className={`${CHIP} border-line bg-surface`}>
              {label(s)}
              {s.type && <span className="text-muted"> · {s.type}</span>}
            </button>
          ))}
      </div>
      {found.length === 0 && (
        <p className="mt-2 text-muted">
          {query.trim() ? "찾는 이름의 장소가 없습니다. 아래에서 새 장소를 제안할 수 있습니다." : "이름으로 찾아 보세요. 공연장·미술관·박물관·도서관·문화회관이 들어 있습니다."}
        </p>
      )}
      {found.length >= 40 && <p className="mt-2 text-muted">더 있습니다. 이름을 더 적으면 좁혀집니다.</p>}
      {note && <p className="mt-2 text-warn">{note}</p>}
    </div>
  );
}
