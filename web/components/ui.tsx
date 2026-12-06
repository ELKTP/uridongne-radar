// 여러 화면이 함께 쓰는 작은 부품: 배지, 칩, 포스터 자리, 항목의 상태 문구.
import Link from "next/link";
import { addDays, clockRange, minutesNowKST, todayKST, weekday } from "@/lib/dates";
import { VERIFY_LABEL, isHandsOn, isPrivate } from "@/lib/labels";
import type { Item } from "@/lib/types";
import Icon from "./Icon";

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
  if (s === e && s === today) {
    // 오늘 하루짜리 행사: 시각이 '11:00~13:00' 처럼 깔끔하게 적혀 있으면 지금 시각과 견준다.
    const clock = clockRange(item.time_text);
    const now = minutesNowKST();
    const hm = (m: number) => `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`;
    if (clock && now < clock[0]) return { label: `오늘 ${hm(clock[0])} 시작`, tone: "soon" };
    if (clock && clock[1] !== null && now >= clock[1]) return { label: "오늘 끝났어요", tone: "past" };
    if (clock && clock[1] !== null) return { label: "진행 중", tone: "now" };
    return { label: "오늘", tone: "now" }; // 시각을 읽을 수 없으면 '진행 중'이라고 단정하지 않는다
  }
  if (s <= today) return { label: e === today ? "오늘 마지막 날" : "진행 중", tone: "now" };
  if (s === addDays(today, 1)) return { label: "내일 시작", tone: "soon" };
  if (s <= addDays(today, 6)) return { label: `${DAYS[weekday(s)]}요일 시작`, tone: "soon" };
  return { label: `${md(s)} 시작`, tone: "soon" };
}

const TONE = {
  free: "bg-ink text-white",
  public: "bg-blue-soft text-blue-text",
  private: "bg-apricot-soft text-apricot-ink",
  confirmed: "bg-surface text-ink shadow-[inset_0_0_0_1px_var(--color-ink)]",
  unconfirmed: "bg-chip text-ink outline-dashed outline-[1.5px] -outline-offset-1 outline-ink",
  now: "bg-butter text-butter-ink",
  soon: "bg-chip text-ink",
  alert: "bg-ink text-butter",
  past: "bg-chip text-sub",
  mine: "bg-surface text-ink shadow-[inset_0_0_0_1.5px_var(--color-ink)]",
} as const;

export function Badge({ tone, children, wrap = false }: { tone: keyof typeof TONE; children: React.ReactNode; wrap?: boolean }) {
  // wrap: 글이 길 수 있는 배지('관심 스팟(긴 이름) · 관심 분야')는 카드 밖으로 넘치지 않게 줄을 바꾼다.
  const size = wrap ? "min-h-[26px] max-w-full py-0.5 text-left leading-[1.35]" : "h-[26px] whitespace-nowrap";
  return (
    <span className={`inline-flex items-center rounded-tag px-2 text-[13px] font-semibold ${size} ${TONE[tone]}`}>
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
      {!benefit && isHandsOn(item) && <Badge tone="soon">체험형</Badge>}
      <Badge tone={item.verify_level}>
        {item.verify_level === "confirmed" && <Icon name="check" size={14} className="mr-0.5" />}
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
  // 7자까지 ('서울형키즈카페'가 잘리지 않게). 좁은 칸에서는 두 줄로 나뉜다.
  const word = isHandsOn(item) ? "체험 전시" : (item.subtype ?? "").split(/[\/·,\s(]/)[0].slice(0, 7) || (priv ? "민간 행사" : "공공 행사");
  return (
    <span
      aria-hidden="true"
      className={`grid shrink-0 place-items-center overflow-hidden break-all rounded-poster px-1 text-center text-[13px] font-bold leading-tight ${tone} ${className}`}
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

/** 캘린더 화면 안의 탭: 주간 일정 ↔ 지난 행사. 지난 행사를 주 메뉴에서 빼고 여기로 모았다 (2026-12-06). */
export function CalendarTabs({ on }: { on: "week" | "past" }) {
  const tab = (active: boolean) =>
    `flex h-11 items-center border-b-[3px] px-3 text-[16px] ${active ? "border-ink font-bold text-ink" : "border-transparent font-semibold text-sub hover:text-ink"}`;
  return (
    <nav aria-label="캘린더 보기" className="border-b border-line bg-surface">
      <div className="mx-auto flex max-w-[1200px] gap-1 px-4 lg:px-8">
        <Link href="/calendar" aria-current={on === "week" ? "page" : undefined} className={tab(on === "week")}>
          주간 일정
        </Link>
        <Link href="/past" aria-current={on === "past" ? "page" : undefined} className={tab(on === "past")}>
          지난 행사
        </Link>
      </div>
    </nav>
  );
}

export function Empty({ children }: { children: React.ReactNode }) {
  return <p className="rounded-card bg-surface px-4 py-6 text-center text-[15px] text-meta">{children}</p>;
}

// ── 단추 모양 ──
/** 주 단추: 화면에 하나만. 파랑 + 또렷한 그림자 */
export const BTN_PRIMARY =
  "press inline-flex h-[52px] items-center justify-center gap-2 rounded-control bg-blue px-5 text-[16px] font-bold text-white shadow-[inset_0_0_0_1.5px_var(--color-ink),3px_3px_0_var(--color-ink)]";
/** 보조 단추: 흰 바탕 + 먹색 테두리 */
export const BTN_LINE =
  "inline-flex h-12 items-center justify-center gap-1.5 rounded-control bg-surface px-4 text-[16px] font-bold text-ink shadow-[inset_0_0_0_1.5px_var(--color-ink)]";
/** 조용한 단추: 흰 바탕 + 옅은 테두리 */
export const BTN_QUIET =
  "inline-flex h-12 items-center justify-center gap-1.5 rounded-control border border-input-line bg-surface px-4 text-[15px] font-semibold text-ink";
/** 위험 단추(테두리형) */
export const BTN_DANGER =
  "inline-flex h-12 items-center justify-center gap-1.5 rounded-control bg-surface px-4 text-[16px] font-bold text-danger shadow-[inset_0_0_0_1.5px_var(--color-danger)]";

/** 목록 화면이 아닌 화면의 흰 머리글 띠: 뒤로 단추 + 윗줄 + 제목 */
export function PageHead({ title, kicker, back = "/", onBack, children }: {
  title: string; kicker?: string; back?: string; onBack?: () => void; children?: React.ReactNode;
}) {
  const box = "grid h-11 w-11 shrink-0 place-items-center rounded-control bg-chip";
  return (
    <header className="shrink-0 border-b-[1.5px] border-ink bg-surface">
      <div className="mx-auto flex max-w-[1200px] items-center gap-3 px-4 py-3 lg:px-8 lg:py-5">
        {onBack ? (
          <button type="button" onClick={onBack} aria-label="뒤로" className={box}>
            <Icon name="back" size={22} />
          </button>
        ) : (
          <Link href={back} aria-label="지도로 돌아가기" className={`${box} lg:hidden`}>
            <Icon name="back" size={22} />
          </Link>
        )}
        <div className="min-w-0 flex-1">
          {kicker && <p className="text-[14px] text-sub">{kicker}</p>}
          <h1 className="text-[22px] font-extrabold tracking-[-0.5px] lg:text-[30px] lg:tracking-[-1px]">{title}</h1>
        </div>
        {children}
      </div>
    </header>
  );
}

/** 빈 목록: 점선 상자 + 기호 + 제목 + 설명 + 단추 하나 */
export function EmptyBox({ icon, title, children, action }: {
  icon: React.ReactNode; title: string; children?: React.ReactNode; action?: React.ReactNode;
}) {
  return (
    <div className="rounded-card border-[1.5px] border-dashed border-dash bg-surface p-5">
      <span className="grid h-14 w-14 place-items-center rounded-full bg-chip shadow-[inset_0_0_0_1px_var(--color-ink)]">{icon}</span>
      <p className="mt-4 text-[19px] font-bold">{title}</p>
      {children && <p className="mt-1.5 text-[16px] leading-[1.6] text-meta">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

/** 화면 전체를 불러오지 못했을 때. 색만으로 알리지 않고 기호와 글을 함께 쓴다. */
export function ErrorBox({ title, children, onRetry }: { title: string; children?: React.ReactNode; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-card border-[1.5px] border-danger bg-surface p-5">
      <span className="grid h-14 w-14 place-items-center rounded-full bg-danger-soft text-danger">
        <Icon name="alert" />
      </span>
      <p className="mt-4 text-[19px] font-bold">{title}</p>
      {children && <p className="mt-1.5 text-[16px] leading-[1.6] text-meta">{children}</p>}
      {onRetry && (
        <button type="button" onClick={onRetry} className={`mt-4 ${BTN_LINE}`}>
          다시 시도
        </button>
      )}
    </div>
  );
}

/** 한 동작이 실패했을 때의 띠 */
export function ErrorLine({ children, onRetry }: { children: React.ReactNode; onRetry?: () => void }) {
  return (
    <p role="alert" className="flex items-center gap-2 rounded-control bg-danger-soft px-3.5 py-3 text-[15px] font-semibold text-danger">
      <Icon name="alert" size={20} className="shrink-0" />
      <span className="min-w-0 flex-1">{children}</span>
      {onRetry && (
        <button type="button" onClick={onRetry} className="shrink-0 font-bold underline">
          다시 시도
        </button>
      )}
    </p>
  );
}

/** 불러오는 동안: 실제 줄과 같은 크기의 회색 덩어리 */
export function Skeleton({ rows = 3 }: { rows?: number }) {
  return (
    <ul aria-busy="true" aria-label="불러오는 중" className="space-y-3">
      {Array.from({ length: rows }, (_, i) => (
        <li key={i} className="flex gap-3 rounded-card bg-surface p-3">
          <span className="bone h-[104px] w-[84px] shrink-0" />
          <span className="flex min-w-0 flex-1 flex-col gap-2.5 py-1">
            <span className="bone h-[26px] w-16" />
            <span className="bone h-4 w-4/5" />
            <span className="bone h-4 w-3/5" />
            <span className="bone h-4 w-[44%]" />
          </span>
        </li>
      ))}
    </ul>
  );
}

/** 입력 묶음: 이름표 → 칸 → 오류 글 → 도움말 */
export function Field({ label, optional = false, error, help, children }: {
  label: string; optional?: boolean; error?: string | null; help?: React.ReactNode; children: React.ReactNode;
}) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[15px] font-bold">
        {label}
        {optional && <span className="font-normal text-sub"> (선택)</span>}
      </span>
      {children}
      {error && (
        <span role="alert" className="mt-1.5 flex items-center gap-1.5 text-[14px] font-semibold text-danger">
          <Icon name="alert" size={18} /> {error}
        </span>
      )}
      {help && <span className="mt-1.5 block text-[14px] leading-[1.5] text-sub">{help}</span>}
    </label>
  );
}

/** 화면 바닥의 링크 줄 */
export function FootLinks() {
  const link = "inline-flex min-h-11 items-center underline";
  return (
    <footer className="flex flex-wrap gap-x-4 px-1 pb-5 pt-1 text-[14px] text-sub">
      <Link href="/about" className={link}>
        서비스 안내
      </Link>
      <Link href="/report" className={link}>
        제보·신고
      </Link>
    </footer>
  );
}
