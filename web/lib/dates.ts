// 날짜 계산은 모두 한국 시간(Asia/Seoul) 기준이다. 날짜는 'YYYY-MM-DD' 문자열로 다룬다.

const DAYS = ["일", "월", "화", "수", "목", "금", "토"];

export function todayKST(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul" }).format(new Date());
}

function toUTC(day: string): Date {
  const [y, m, d] = day.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d));
}

export function addDays(day: string, n: number): string {
  const t = toUTC(day);
  t.setUTCDate(t.getUTCDate() + n);
  return t.toISOString().slice(0, 10);
}

export function weekday(day: string): number {
  return toUTC(day).getUTCDay();
}

export type Period = "today" | "week" | "weekend" | "pick";

/** 시기 단추가 가리키는 기간. 이번 주는 오늘부터 일요일까지, 주말은 다가오는 토·일. */
export function periodRange(period: Period, picked: string): [string, string] {
  const today = todayKST();
  const w = weekday(today);
  if (period === "today") return [today, today];
  if (period === "pick") return [picked || today, picked || today];
  const sunday = addDays(today, (7 - w) % 7);
  if (period === "week") return [today, sunday];
  if (w === 0) return [today, today];
  return [addDays(today, 6 - w), sunday];
}

export function formatDay(day: string | null, withYear = false): string {
  if (!day) return "";
  const [y, m, d] = day.split("-").map(Number);
  const showYear = withYear || String(y) !== todayKST().slice(0, 4);
  return `${showYear ? `${y}년 ` : ""}${m}월 ${d}일(${DAYS[weekday(day)]})`;
}

export function formatRange(start: string | null, end: string | null): string {
  if (!start && !end) return "";
  if (!end || start === end) return formatDay(start ?? end);
  if (!start) return `~ ${formatDay(end)}`;
  return `${formatDay(start)} ~ ${formatDay(end)}`;
}

export function formatDateTime(iso: string): string {
  return new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul",
    month: "long",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(iso));
}

export function daysLeft(day: string): number {
  return Math.round((toUTC(day).getTime() - toUTC(todayKST()).getTime()) / 86400000);
}
