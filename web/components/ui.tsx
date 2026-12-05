// 여러 화면이 함께 쓰는 작은 부품: 배지, 칩, 포스터 자리, 항목의 상태 문구.
import { addDays, todayKST, weekday } from "@/lib/dates";
import { VERIFY_LABEL, isPrivate } from "@/lib/labels";
import type { Item } from "@/lib/types";

const DAYS = ["일", "월", "화", "수", "목", "금", "토"];

/** '12.6' 꼴의 짧은 날짜 */
export function md(day: string | null): string {
  if (!day) return "";
  const [, m, d] = day.split("-").map(Number);
  return `${m}.${d}`;
}

/** '12.6(토)' */
export function mdw(day: string | null): string {
  return day ? `${md(day)}(${DAYS[weekday(day)]})` : "";
}

export function isFree(item: Item): boolean {
  const c = item.cost_text ?? "";
  return /무료/.test(c) && !/유료|[1-9][\d,]*\s*원/.test(c);
}

export type Status = { label: string; tone: "now" | "soon" | "alert" | "past" };

/** 오늘 기준의 진행 상태. 시각은 원문 표기가 제각각이라 날짜로만 가른다. */
export function statusOf(item: Item, today = todayKST()): Status | null {
  if (item.state === "cancelled") return { label: "취소", tone: "alert" };
  if (item.category === "benefit") return null;
  const s = item.start_date ?? item.end_date;
  const e = item.end_date ?? item.start_date;
  if (!s || !e) return null;
  if (e < today) return { label: "종료", tone: "past" };
  if (s <= today) return { label: e === today && s !== e ? "오늘 마지막 날" : "진행 중", tone: "now" };
  if (s === addDays(today, 1)) return { label: "내일 시작", tone: "soon" };
  if (s <= addDays(today, 6)) return { label: `${DAYS[weekday(s)]}요일 시작`, tone: "soon" };
  return { label: `${md(s)} 시작`, tone: "soon" };
}

const TONE = {
  free: "bg-ink text-white",
  public: "bg-blue-soft text-blue-text",
  private: "bg-apricot-soft text-apricot-ink",
  confirmed: "bg-surface text-ink shadow-[inset_0_0_0_1px_#15172b]",
  unconfirmed: "bg-chip text-ink outline-dashed outline-[1.5px] -outline-offset-1 outline-ink",
  now: "bg-butter text-butter-ink",
  soon: "bg-chip text-ink",
  alert: "bg-ink text-butter",
  past: "bg-chip text-sub",
  mine: "bg-surface text-ink shadow-[inset_0_0_0_1.5px_#15172b]",
} as const;

export function Badge({ tone, children }: { tone: keyof typeof TONE; children: React.ReactNode }) {
  return (
    <span className={`inline-flex h-[26px] items-center whitespace-nowrap rounded-tag px-2 text-[13px] font-semibold ${TONE[tone]}`}>
      {children}
    </span>
  );
}

/** 무료 → 공공/민간(또는 혜택) → 확인 수준 순의 배지 줄 */
export function ItemBadges({ item, status }: { item: Item; status?: Status | null }) {
  const benefit = item.category === "benefit";
  return (
    <span className="flex flex-wrap items-center gap-1.5">
      {status && <Badge tone={status.tone}>{status.label}</Badge>}
      {item.state === "changed" && <Badge tone="alert">변경</Badge>}
      {!benefit && isFree(item) && <Badge tone="free">무료</Badge>}
      {benefit ? (
        <Badge tone="public">혜택</Badge>
      ) : (
        <Badge tone={isPrivate(item.category) ? "private" : "public"}>{isPrivate(item.category) ? "민간" : "공공"}</Badge>
      )}
      <Badge tone={item.verify_level}>
        {item.verify_level === "confirmed" && "✓ "}
        {VERIFY_LABEL[item.verify_level]}
      </Badge>
    </span>
  );
}

export function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={`h-11 shrink-0 whitespace-nowrap rounded-control px-3 text-[16px] font-bold ${
        on ? "bg-ink text-white" : "bg-chip text-ink lg:bg-surface"
      }`}
    >
      {children}
    </button>
  );
}

/** 포스터 자리. 그림은 싣지 않고, 구분 색 상자에 종류를 적는다. */
export function Poster({ item, past = false, className = "" }: { item: Item; past?: boolean; className?: string }) {
  const priv = isPrivate(item.category);
  const tone = past ? "bg-poster-past text-sub" : priv ? "bg-poster-private text-apricot-ink" : "bg-poster-public text-blue-text";
  const word = (item.subtype ?? "").split(/[\/·,\s(]/)[0].slice(0, 6) || (priv ? "민간 행사" : "공공 행사");
  return (
    <span
      aria-hidden="true"
      className={`grid shrink-0 place-items-center rounded-poster px-1 text-center text-[13px] font-bold leading-tight ${tone} ${className}`}
    >
      {word}
    </span>
  );
}

/** 화면 맨 위의 띠: 윗줄 + 제목 + 오른쪽 단추들 */
export function Band({ tone = "white", kicker, title, children }: {
  tone?: "white" | "butter" | "blue"; kicker: string; title: React.ReactNode; children?: React.ReactNode;
}) {
  const style = {
    white: "bg-surface text-ink border-b-[1.5px] border-ink",
    butter: "bg-butter text-ink",
    blue: "bg-blue text-white",
  }[tone];
  const sub = { white: "text-sub", butter: "text-butter-ink", blue: "text-white/90" }[tone];
  return (
    <div className={style}>
      <div className="mx-auto flex max-w-[1200px] flex-wrap items-end gap-x-4 gap-y-3 px-4 py-4 lg:px-8 lg:py-6">
        <div className="min-w-0 flex-1">
          <p className={`text-[14px] ${sub}`}>{kicker}</p>
          <h1 className="mt-0.5 text-[22px] font-extrabold tracking-[-0.5px] lg:text-[34px] lg:tracking-[-1px]">{title}</h1>
        </div>
        {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
      </div>
    </div>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <p className="rounded-card bg-surface px-4 py-6 text-center text-[15px] text-meta">{children}</p>;
}
