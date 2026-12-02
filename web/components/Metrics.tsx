"use client";

import { useEffect, useState } from "react";
import { formatDay } from "@/lib/dates";
import { supabase } from "@/lib/supabase";

type Row = { day: string; name: string; value: number; detail: unknown };
type Channel = { org: string; name: string; path: string; last: string | null };

const PATH_LABEL: Record<string, string> = {
  api: "공공 API",
  feed: "피드 구독",
  crawl: "자동 수집",
  inbox: "수신함",
  manual: "사람 확인",
  request: "기관 요청",
};
const percent = (v: number | undefined) => (v === undefined ? "확인되지 않음" : `${Math.round(v * 100)}%`);

/** 서비스 안내의 지표 공개 (docs/05 11장). 하루 한 번 집계한 값을 그대로 보인다. */
export default function Metrics() {
  const [rows, setRows] = useState<Row[] | null>(null);

  useEffect(() => {
    let alive = true;
    (async () => {
      const db = supabase();
      const latest = await db.from("metric_daily").select("day").order("day", { ascending: false }).limit(1);
      const day = latest.data?.[0]?.day;
      const all = day ? await db.from("metric_daily").select("day,name,value,detail").eq("day", day) : null;
      if (alive) setRows((all?.data as Row[]) ?? []);
    })();
    return () => {
      alive = false;
    };
  }, []);

  if (rows === null) return <p className="mt-1 text-muted">불러오는 중…</p>;
  if (rows.length === 0) return <p className="mt-1 text-muted">아직 집계된 지표가 없습니다.</p>;

  const get = (name: string) => rows.find((r) => r.name === name);
  const detail = (name: string) => (get(name)?.detail ?? {}) as Record<string, number>;
  const channels = ((get("channels")?.detail as Channel[]) ?? []).slice();
  const facts: [string, string, string][] = [
    ["수집 경로 지정률", percent(get("path_rate")?.value), `감시 목록 ${detail("path_rate").total ?? "-"}곳 중 경로가 정해진 비율`],
    ["자동 채널 가동률", percent(get("uptime_channels")?.value), `자동 수집 ${detail("uptime_channels").total ?? "-"}곳 중 최근 48시간 안에 성공한 비율`],
    ["장소 탐색 가동률", percent(get("uptime_spots")?.value), `탐색 대상 ${detail("uptime_spots").total ?? "-"}곳 중 최근 48시간 안에 탐색한 비율`],
    ["사람 확인 대기", `${get("review_open")?.value ?? "-"}건`, "운영자가 직접 확인해야 하는 과제"],
    ["진행·예정 항목", `${get("items_live")?.value ?? "-"}건`, `행사 ${detail("items_live").events ?? "-"}건, 그중 공지 확인불가 ${detail("items_live").unconfirmed ?? "-"}건`],
  ];

  return (
    <div className="mt-2">
      <p className="text-muted">집계일: {formatDay(rows[0].day, true)} · 하루 한 번 갱신</p>
      <dl className="mt-2 divide-y divide-line border-y border-line">
        {facts.map(([label, value, note]) => (
          <div key={label} className="grid grid-cols-[8.5rem_4.5rem_1fr] gap-2 py-2">
            <dt>{label}</dt>
            <dd className="font-bold">{value}</dd>
            <dd className="text-muted">{note}</dd>
          </div>
        ))}
      </dl>
      <details className="mt-3">
        <summary className="cursor-pointer underline">채널별 수집 경로와 최종 점검일 ({channels.length}곳)</summary>
        <p className="mt-2 text-muted">
          ‘사람 확인’ 채널은 운영자가 직접 열어 보는 곳입니다. 점검일이 비어 있으면 아직 점검하지 못한 채널입니다.
        </p>
        <table className="mt-2 w-full text-left text-[13px]">
          <thead>
            <tr className="border-b border-line text-muted">
              <th className="py-1 pr-2 font-normal">채널</th>
              <th className="py-1 pr-2 font-normal">경로</th>
              <th className="py-1 font-normal">최종 점검일</th>
            </tr>
          </thead>
          <tbody>
            {channels.map((c) => (
              <tr key={`${c.org}/${c.name}`} className="border-b border-line align-top">
                <td className="py-1 pr-2">
                  {c.org} — {c.name}
                </td>
                <td className="whitespace-nowrap py-1 pr-2">{PATH_LABEL[c.path] ?? c.path}</td>
                <td className="whitespace-nowrap py-1">{c.last ?? <span className="text-muted">아직 없음</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}
