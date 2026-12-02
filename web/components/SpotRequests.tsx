"use client";

import { useCallback, useEffect, useState } from "react";
import { supabase } from "@/lib/supabase";

type Request = { id: string; region_id: string; name: string; status: "open" | "approved" | "rejected"; reply: string | null };
const STATUS = { open: "확인 중", approved: "추가됨", rejected: "받지 않음" } as const;
const MAX_OPEN = 5;

/** 새 관심 장소 제안. 운영자가 확인해 받아들이면 관심 장소 목록에 생긴다. */
export default function SpotRequests({
  userId,
  regions,
}: {
  userId: string;
  regions: { id: string; name: string }[];
}) {
  const [rows, setRows] = useState<Request[] | null | undefined>(undefined); // null: 아직 쓸 수 없음
  const [region, setRegion] = useState("");
  const [name, setName] = useState("");
  const [memo, setMemo] = useState("");
  const [note, setNote] = useState("");

  const load = useCallback(async () => {
    const { data, error } = await supabase()
      .from("spot_request")
      .select("id,region_id,name,status,reply")
      .order("created_at", { ascending: false })
      .limit(20);
    setRows(error ? null : ((data as Request[]) ?? []));
  }, []);

  useEffect(() => {
    const timer = setTimeout(load, 0);
    return () => clearTimeout(timer);
  }, [load]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const clean = name.trim().replace(/\s+/g, " ");
    const where = region || regions[0]?.id;
    if (clean.length < 2 || !where) return setNote("장소 이름을 두 글자 이상 적어 주세요.");
    if ((rows ?? []).filter((r) => r.status === "open").length >= MAX_OPEN)
      return setNote(`확인 중인 제안이 ${MAX_OPEN}건 있습니다. 처리된 뒤에 더 보내 주세요.`);
    const { error } = await supabase()
      .from("spot_request")
      .insert({ user_id: userId, region_id: where, name: clean.slice(0, 40), note: memo.trim().slice(0, 200) || null });
    if (error) return setNote("보내지 못했습니다. 잠시 뒤 다시 눌러 주세요.");
    setName("");
    setMemo("");
    setNote("보냈습니다. 운영자가 확인한 뒤 관심 장소에 추가합니다.");
    load();
  }

  if (rows === undefined || regions.length === 0) return null;
  if (rows === null) return <p className="mt-4 text-muted">새 관심 장소 제안은 준비 중입니다.</p>;
  const regionName = (id: string) => regions.find((r) => r.id === id)?.name ?? id;

  return (
    <details className="mt-4">
      <summary className="cursor-pointer underline">찾는 장소가 없나요? 새 관심 장소 제안</summary>
      <p className="mt-2 text-muted">
        광장, 공원, 시장, 상권, 문화시설처럼 누구나 갈 수 있는 곳만 받습니다. 개인의 집이나 사업장은 받지 않습니다.
        운영자가 확인한 뒤 추가하며, 추가되면 그 장소의 행사를 찾는 탐색이 시작됩니다.
      </p>
      <form onSubmit={submit} className="mt-2 flex flex-wrap items-end gap-2">
        <label className="text-muted">
          지역
          <select value={region || regions[0].id} onChange={(e) => setRegion(e.target.value)} className="mt-1 block rounded-md border border-line bg-surface px-2 py-2 text-ink">
            {regions.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-muted">
          장소 이름
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={40} placeholder="예: 남산골한옥마을" className="mt-1 block w-48 rounded-md border border-line bg-surface px-2 py-2 text-ink" />
        </label>
        <label className="min-w-0 flex-1 text-muted">
          한마디 (선택)
          <input value={memo} onChange={(e) => setMemo(e.target.value)} maxLength={200} className="mt-1 block w-full rounded-md border border-line bg-surface px-2 py-2 text-ink" />
        </label>
        <button type="submit" className="rounded-md bg-ink px-4 py-2 font-semibold text-white">
          제안 보내기
        </button>
      </form>
      {note && <p className="mt-2">{note}</p>}
      {rows.length > 0 && (
        <ul className="mt-3 divide-y divide-line border-y border-line">
          {rows.map((r) => (
            <li key={r.id} className="flex flex-wrap items-baseline gap-2 py-2">
              <span className="font-semibold">{r.name}</span>
              <span className="text-muted">{regionName(r.region_id)}</span>
              <span className="ml-auto">{STATUS[r.status]}</span>
              {r.reply && <span className="w-full text-muted">{r.reply}</span>}
            </li>
          ))}
        </ul>
      )}
    </details>
  );
}
