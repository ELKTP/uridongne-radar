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

const DAY_INDEX: Record<string, number> = { 일: 0, 월: 1, 화: 2, 수: 3, 목: 4, 금: 5, 토: 6 };
const WEEKDAYS = new Set([1, 2, 3, 4, 5]);
const WEEKEND = new Set([0, 6]);

/**
 * 이름·시간 표기에 요일이 분명히 적힌 행사가 여는 요일들 (0=일 … 6=토). 적히지 않았으면 null: 매일 여는 것으로 본다.
 * 분명한 꼴만 읽는다. 이름 끝의 '-목', 이름의 '[평일…]'·'(주말)', 시간 표기 맨 앞의 '평일'·'주말'·'화-금'·'매주 토요일'.
 * 다른 요일의 시간이 함께 적힌 표기('평일 19:30 주말 15:00')는 읽지 않는다.
 * (2026-12-05 2차 베타테스트: 주말 목록에 '[평일/단체]', '…-목' 프로그램이 진행 중으로 섞임)
 */
export function openWeekdays(title: string, timeText: string | null | undefined): Set<number> | null {
  const tail = /[-–]\s*([월화수목금토일])\s*$/.exec(title.trim());
  if (tail) return new Set([DAY_INDEX[tail[1]]]);
  if (/[[(]\s*평일/.test(title)) return WEEKDAYS;
  if (/[[(]\s*주말/.test(title)) return WEEKEND;
  const time = (timeText ?? "").trim();
  if (!time || time.includes("\n")) return null;
  const every = /^매주\s*([월화수목금토일])요일(.*)$/.exec(time);
  const range = /^([월화수목금토일])(?:요일)?\s*[-~–]\s*([월화수목금토일])(?:요일)?(.*)$/.exec(time);
  const word = /^(평일|주말)(.*)$/.exec(time);
  const rest = (every?.[2] ?? range?.[3] ?? word?.[2] ?? "").replace(/\d+일/g, "");
  if (/[월화수목금토일]요일|평일|주말|공휴일|[토일]/.test(rest)) return null; // 다른 요일도 함께 적혀 있다
  if (every) return new Set([DAY_INDEX[every[1]]]);
  if (word) return word[1] === "평일" ? WEEKDAYS : WEEKEND;
  if (range) {
    const days = new Set<number>();
    for (let d = DAY_INDEX[range[1]]; ; d = (d + 1) % 7) {
      days.add(d);
      if (d === DAY_INDEX[range[2]]) break;
    }
    return days;
  }
  return null;
}

/** 이 기간(from~to) 안에 행사가 실제로 여는 날이 하루라도 있는가. 요일이 적히지 않은 행사는 기간만 본다. */
export function opensWithin(
  item: { title: string; time_text: string | null; start_date: string | null; end_date: string | null },
  from: string,
  to: string,
): boolean {
  const days = openWeekdays(item.title, item.time_text);
  if (!days) return true;
  const start = item.start_date ?? item.end_date ?? from;
  const end = item.end_date ?? item.start_date ?? to;
  let day = start > from ? start : from;
  const last = end < to ? end : to;
  for (let i = 0; i < 7 && day <= last; i++, day = addDays(day, 1)) if (days.has(weekday(day))) return true;
  return false;
}
