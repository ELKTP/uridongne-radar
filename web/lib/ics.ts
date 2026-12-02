import { addDays } from "./dates";
import type { Item } from "./types";

// 캘린더 파일(.ics). 시간은 원문 표기 그대로라 시각을 지어내지 않고 '종일 일정'으로 만든다.

const esc = (text: string) =>
  text.replace(/\\/g, "\\\\").replace(/\n/g, "\\n").replace(/([,;])/g, "\\$1");
const compact = (day: string) => day.replace(/-/g, "");

/** 캘린더에 넣을 날짜. 행사는 기간, 날짜가 없는 혜택은 신청 마감일 하루. 없으면 null. */
export function icsDates(item: Item): [string, string] | null {
  const start = item.start_date ?? item.apply_end;
  if (!start) return null;
  return [start, item.start_date ? (item.end_date ?? start) : start];
}

function fold(line: string): string {
  // 한 줄은 75옥텟까지 (RFC 5545). 한글은 3옥텟이라 넉넉히 20자씩 끊는다.
  const parts: string[] = [];
  for (let i = 0; i < line.length; i += 20) parts.push(line.slice(i, i + 20));
  return parts.join("\r\n ");
}

export function toICS(items: Item[], origin: string): string {
  const stamp = new Date().toISOString().replace(/[-:]/g, "").slice(0, 15) + "Z";
  const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//uridongne-radar//KO", "CALSCALE:GREGORIAN"];
  for (const item of items) {
    const dates = icsDates(item);
    if (!dates) continue;
    const notes = [
      item.time_text ? `시간: ${item.time_text}` : "",
      item.apply_end ? `신청 마감: ${item.apply_end}` : "",
      item.verify_level === "unconfirmed" ? "주최 측 공지를 찾지 못한 항목입니다." : "",
      "참여 전 원문을 확인하세요.",
      origin,
    ].filter(Boolean);
    lines.push(
      "BEGIN:VEVENT",
      `UID:${item.id}@uridongne-radar`,
      `DTSTAMP:${stamp}`,
      `DTSTART;VALUE=DATE:${compact(dates[0])}`,
      `DTEND;VALUE=DATE:${compact(addDays(dates[1], 1))}`, // 종료일 다음 날 (끝은 포함하지 않음)
      fold(`SUMMARY:${esc(item.title)}`),
      ...(item.place_text ? [fold(`LOCATION:${esc(item.place_text)}`)] : []),
      fold(`DESCRIPTION:${esc(notes.join("\n"))}`),
      "END:VEVENT",
    );
  }
  lines.push("END:VCALENDAR");
  return lines.join("\r\n") + "\r\n";
}

/** Google 캘린더의 '일정 만들기' 화면을 여는 주소. 파일 없이 바로 넣을 수 있다. */
export function googleCalendarUrl(item: Item, origin: string): string | null {
  const dates = icsDates(item);
  if (!dates) return null;
  const details = [
    item.time_text ? `시간: ${item.time_text}` : "",
    item.apply_end ? `신청 마감: ${item.apply_end}` : "",
    "참여 전 원문을 확인하세요.",
    origin,
  ].filter(Boolean);
  const query = new URLSearchParams({
    action: "TEMPLATE",
    text: item.title,
    dates: `${compact(dates[0])}/${compact(addDays(dates[1], 1))}`,
    details: details.join("\n"),
    location: item.place_text ?? "",
  });
  return `https://calendar.google.com/calendar/render?${query}`;
}

export function downloadICS(items: Item[], name: string): void {
  const blob = new Blob([toICS(items, window.location.origin)], { type: "text/calendar;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `${name}.ics`;
  a.click();
  URL.revokeObjectURL(a.href);
}
