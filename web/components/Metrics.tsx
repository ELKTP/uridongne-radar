"use client";

import { useEffect, useState } from "react";
import { addDays, formatDay, todayKST } from "@/lib/dates";
import { supabase } from "@/lib/supabase";
import Icon from "./Icon";
import { md } from "./ui";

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
const TAG = "inline-flex h-[26px] shrink-0 items-center whitespace-nowrap rounded-tag px-2 text-[13px] font-semibold";

/** 작은 티켓 꼴의 숫자 지표 */
function Ticket({ label, value, unit, note }: { label: string; value: string; unit: string; note: string }) {
  return (
    <div className="overflow-hidden rounded-control bg-surface">
      <dt className="bg-butter px-3.5 py-2 text-[14px] font-bold text-butter-ink">{label}</dt>
      <dd className="tear px-3.5 pb-3 pt-2">
        <span className="font-print text-[34px] font-extrabold leading-[1.15]">{value}</span>
        <span className="ml-0.5 text-[16px] font-bold">{unit}</span>
        <span className="mt-0.5 block text-[14px] leading-[1.45] text-meta">{note}</span>
      </dd>
    </div>
  );
}

/** 서비스 안내의 지표 공개 (docs/05 11장). 하루 한 번 집계한 값을 그대로 보인다. */
export default function Metrics() {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [all, setAll] = useState(false);

  useEffect(() => {
    let alive = true;
    (async () => {
      const db = supabase();
      const latest = await db.from("metric_daily").select("day").order("day", { ascending: false }).limit(1);
      const day = latest.data?.[0]?.day;
      const got = day ? await db.from("metric_daily").select("day,name,value,detail").eq("day", day) : null;
      if (alive) setRows((got?.data as Row[]) ?? []);
    })();
    return () => {
      alive = false;
    };
  }, []);

  if (rows === null)
    return (
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4" aria-busy="true" aria-label="불러오는 중">
        {[0, 1, 2, 3].map((i) => (
          <span key={i} className="bone h-[124px] !rounded-control" />
        ))}
      </div>
    );
  if (rows.length === 0) return <p className="rounded-card bg-surface p-4 text-[16px] text-meta">아직 집계된 지표가 없어요.</p>;

  const get = (name: string) => rows.find((r) => r.name === name);
  const detail = (name: string) => (get(name)?.detail ?? {}) as Record<string, number>;
  const pct = (name: string): [string, string] => {
    const v = get(name)?.value;
    return v === undefined ? ["-", ""] : [String(Math.round(v * 100)), "%"];
  };
  const num = (name: string) => String(get(name)?.value ?? "-");
  const channels = ((get("channels")?.detail as Channel[]) ?? []).slice();
  const day = rows[0].day;
  const fresh = addDays(todayKST(), -2);
  const shown = all ? channels : channels.slice(0, 8);
  const status = (c: Channel) =>
    !c.last ? (
      <span className={`${TAG} bg-chip text-sub`}>아직 없음</span>
    ) : c.last.slice(0, 10) >= fresh ? (
      <span className={`${TAG} bg-surface shadow-[inset_0_0_0_1px_var(--color-ink)]`}>정상</span>
    ) : (
      <span className={`${TAG} bg-butter text-butter-ink`}>늦어짐</span>
    );
  const when = (c: Channel) => (c.last ? md(c.last.slice(0, 10)) : "-");

  return (
    <div className="space-y-3 lg:space-y-4">
      <p className="flex items-center gap-1.5 px-1 text-[14px] text-meta">
        <Icon name="clock" size={18} /> {formatDay(day, true)} 집계 · 하루 한 번 갱신
      </p>
      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Ticket label="경로 지정률" value={pct("path_rate")[0]} unit={pct("path_rate")[1]} note={`감시 목록 ${detail("path_rate").total ?? "-"}곳 중 수집 경로가 정해진 비율`} />
        <Ticket label="자동 채널 가동률" value={pct("uptime_channels")[0]} unit={pct("uptime_channels")[1]} note={`자동 수집 ${detail("uptime_channels").total ?? "-"}곳 중 최근 48시간 안에 성공한 비율`} />
        <Ticket label="사람 확인 대기" value={num("review_open")} unit="건" note="운영자가 직접 확인해야 하는 과제" />
        <Ticket label="진행·예정 항목" value={num("items_live")} unit="건" note={`행사 ${detail("items_live").events ?? "-"}건, 그중 공지 확인불가 ${detail("items_live").unconfirmed ?? "-"}건`} />
      </dl>
      <p className="px-1 text-[14px] text-meta">
        장소 탐색 가동률 {pct("uptime_spots").join("")} · 탐색 대상 {detail("uptime_spots").total ?? "-"}곳 중 최근 48시간 안에 탐색한 비율
      </p>

      <section className="rounded-card bg-surface p-4 lg:p-5">
        <h2 className="text-[19px] font-bold">채널별 최종 점검일</h2>
        <p className="mt-1 text-[14px] leading-[1.5] text-sub">
          ‘사람 확인’ 채널은 운영자가 직접 열어 보는 곳이에요. ‘늦어짐’은 마지막 점검이 이틀을 넘긴 채널이에요.
        </p>
        <table className="mt-3 w-full text-left">
          <thead>
            <tr className="border-b-[1.5px] border-ink text-[14px] text-meta">
              <th className="py-2 pr-2 font-bold">
                채널<span className="lg:hidden"> · 최종 점검</span>
              </th>
              <th className="hidden py-2 pr-2 font-bold lg:table-cell">구분</th>
              <th className="hidden py-2 pr-2 font-bold lg:table-cell">최종 점검</th>
              <th className="py-2 text-right font-bold">상태</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((c) => (
              <tr key={`${c.org}/${c.name}`} className="border-b border-line">
                <td className="py-3 pr-2">
                  <span className="block text-[16px] font-bold leading-[1.35]">
                    {c.org}: {c.name}
                  </span>
                  <span className="block text-[14px] text-meta lg:hidden">
                    {PATH_LABEL[c.path] ?? c.path} · {when(c)}
                  </span>
                </td>
                <td className="hidden whitespace-nowrap py-3 pr-2 text-[15px] text-meta lg:table-cell">{PATH_LABEL[c.path] ?? c.path}</td>
                <td className="hidden whitespace-nowrap py-3 pr-2 text-[15px] text-meta lg:table-cell">{when(c)}</td>
                <td className="py-3 text-right">{status(c)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {channels.length > 8 && (
          <button type="button" aria-expanded={all} onClick={() => setAll(!all)} className="mt-3 flex h-12 w-full items-center justify-center gap-1 rounded-control bg-chip text-[15px] font-bold">
            {all ? "접기" : `${channels.length}곳 모두 보기`} <Icon name="chevron" size={18} className={all ? "rotate-180" : ""} />
          </button>
        )}
      </section>
    </div>
  );
}
