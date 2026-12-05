"use client";

import { useEffect, useState } from "react";
import { shortName } from "@/lib/region";
import { supabase } from "@/lib/supabase";
import Icon from "./Icon";
import { md } from "./ui";

type Request = { id: string; region_id: string; name: string; status: "open" | "approved" | "rejected"; reply: string | null; created_at: string };

/** 내가 보낸 관심 스팟 제안의 처리 상황. reload 가 바뀌면 다시 읽는다. */
export default function SpotRequests({ regions, reload = 0 }: { regions: { id: string; name: string }[]; reload?: number }) {
  const [rows, setRows] = useState<Request[] | null | undefined>(undefined); // null: 읽지 못함

  useEffect(() => {
    let alive = true;
    supabase()
      .from("spot_request")
      .select("id,region_id,name,status,reply,created_at")
      .order("created_at", { ascending: false })
      .limit(20)
      .then(({ data, error }) => alive && setRows(error ? null : ((data as Request[]) ?? [])));
    return () => {
      alive = false;
    };
  }, [reload]);

  if (rows === undefined) return <span className="bone mt-3 block h-5 w-1/2" />;
  if (rows === null) return <p className="mt-2 text-[15px] text-meta">제안 내역을 불러오지 못했어요.</p>;
  if (rows.length === 0) return <p className="mt-2 text-[15px] text-meta">아직 보낸 제안이 없어요.</p>;
  const regionName = (id: string) => shortName(regions.find((r) => r.id === id)?.name ?? "");
  const day = (at: string) => md(new Date(at).toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" }));
  const tag = "inline-flex h-[26px] shrink-0 items-center gap-1 rounded-tag px-2 text-[13px] font-semibold";

  return (
    <ul className="mt-1 divide-y divide-line">
      {rows.map((r) => (
        <li key={r.id} className="flex items-center gap-3 py-3">
          <div className="min-w-0 flex-1">
            <p className="text-[16px] font-bold">{r.name}</p>
            <p className="text-[14px] text-meta">
              {[regionName(r.region_id), `${day(r.created_at)} 제안`].filter(Boolean).join(" · ")}
            </p>
            {r.status === "rejected" && r.reply && <p className="text-[14px] text-meta">사유: {r.reply}</p>}
          </div>
          {r.status === "open" && <span className={`${tag} bg-butter text-butter-ink`}>검토 중</span>}
          {r.status === "approved" && (
            <span className={`${tag} bg-surface shadow-[inset_0_0_0_1px_var(--color-ink)]`}>
              <Icon name="check" size={14} /> 승인
            </span>
          )}
          {r.status === "rejected" && <span className={`${tag} bg-danger-soft text-danger`}>반려</span>}
        </li>
      ))}
    </ul>
  );
}
