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
  // 해가 바뀌는 기간은 양쪽에 연도를 적는다 ('2015년 11월 21일 ~ 12월 31일' 로 읽히지 않게).
  const across = start.slice(0, 4) !== end.slice(0, 4);
  return `${formatDay(start, across)} ~ ${formatDay(end, across)}`;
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

/** 지금 한국 시간의 시·분을 분으로 (예: 15:58 → 958). */
export function minutesNowKST(): number {
  const [h, m] = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Seoul", hour: "2-digit", minute: "2-digit", hour12: false })
    .format(new Date())
    .split(":")
    .map(Number);
  return (h % 24) * 60 + m;
}

/** '11:00~13:00', '17:00' 처럼 시각만 깔끔하게 적힌 표기를 [시작, 끝] 분으로. 요일·회차가 섞인 표기는 읽지 않는다(null). */
export function clockRange(text: string | null | undefined): [number, number | null] | null {
  const m = /^(\d{1,2}):(\d{2})(?:\s*[~\-–]\s*(\d{1,2}):(\d{2}))?$/.exec((text ?? "").trim());
  if (!m) return null;
  const start = Number(m[1]) * 60 + Number(m[2]);
  const end = m[3] ? Number(m[3]) * 60 + Number(m[4]) : null;
  if (start >= 24 * 60 || (end !== null && end <= start)) return null; // 00:00~00:00 같은 빈 값도 여기서 걸러진다
  return [start, end];
}

/** 화면에 보일 시간 표기. 값이 없다는 뜻의 '00:00~00:00' 은 보이지 않는다. */
export function shownTime(text: string | null | undefined): string | null {
  const t = (text ?? "").trim();
  return !t || /^0?0:00\s*[~\-–]\s*0?0:00$/.test(t) ? null : t;
}

export function daysLeft(day: string): number {
  return Math.round((toUTC(day).getTime() - toUTC(todayKST()).getTime()) / 86400000);
}
