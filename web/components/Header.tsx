"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import Icon, { Logo, type IconName } from "@/components/Icon";
import { setRegion, useRegion } from "@/lib/region";

// 주 메뉴. PC 는 머리글에, 모바일은 화면 아래에 둔다.
const MAIN: { href: string; label: string; icon: IconName; on: string }[] = [
  { href: "/", label: "지도", icon: "map", on: "bg-blue-soft text-blue-text" },
  { href: "/calendar", label: "캘린더", icon: "calendar", on: "bg-butter text-ink" },
  { href: "/spots", label: "관심 스팟", icon: "star", on: "bg-blue text-white" },
  { href: "/past", label: "지난 행사", icon: "clock", on: "shadow-[inset_0_0_0_1.5px_#15172b] text-ink" },
];
const SIDE: { href: string; label: string; icon: IconName }[] = [
  { href: "/benefits", label: "혜택", icon: "gift" },
  { href: "/about", label: "안내", icon: "info" },
  { href: "/me", label: "내 정보", icon: "user" },
];

function isOn(path: string, href: string) {
  return href === "/" ? path === "/" : path.startsWith(href);
}

function RegionSelect({ className = "" }: { className?: string }) {
  const router = useRouter();
  const view = useRegion();
  return (
    <select
      aria-label="지역 선택"
      value={view.id}
      onChange={(e) => (e.target.value === "+" ? router.push("/me") : setRegion(e.target.value))}
      className={`h-11 min-w-0 rounded-control border border-input-line bg-surface px-2 text-[15px] font-semibold ${className}`}
    >
      {!view.options.some((o) => o.id === view.id) && <option value={view.id}>{view.label}</option>}
      {view.options.map((o) => (
        <option key={o.id} value={o.id}>
          {o.name}
        </option>
      ))}
      {view.limited && <option value="+">＋ 관심 지역 추가</option>}
    </select>
  );
}

export default function Header() {
  const path = usePathname();
  return (
    <header className="z-30 flex shrink-0 items-center gap-2 border-b-[1.5px] border-ink bg-surface px-3 py-2 lg:gap-4 lg:px-6">
      <Link href="/" className="flex shrink-0 items-center gap-2">
        <Logo />
        <span className="hidden font-print text-[19px] font-black tracking-tight min-[430px]:inline lg:text-[22px]">우리동네레이다</span>
      </Link>
      <RegionSelect className="max-w-[11rem] shrink" />

      <nav className="ml-2 hidden items-center gap-1 lg:flex" aria-label="주 메뉴">
        {MAIN.map((n) => {
          const on = isOn(path, n.href);
          return (
            <Link
              key={n.href}
              href={n.href}
              aria-current={on ? "page" : undefined}
              className={`flex h-11 items-center rounded-control px-4 text-[16px] ${
                on ? `font-bold ${n.on}` : "font-semibold text-ink hover:bg-chip"
              }`}
            >
              {n.label}
            </Link>
          );
        })}
      </nav>

      <nav className="ml-auto flex items-center gap-1" aria-label="보조 메뉴">
        {SIDE.map((n) => {
          const on = isOn(path, n.href);
          return (
            <Link
              key={n.href}
              href={n.href}
              aria-current={on ? "page" : undefined}
              aria-label={n.label}
              className={`flex h-11 min-w-11 items-center justify-center gap-1.5 rounded-control px-2 text-[15px] lg:px-3 ${
                on ? "font-bold text-ink shadow-[inset_0_0_0_1.5px_#15172b]" : "font-semibold text-sub hover:text-blue-text"
              }`}
            >
              <Icon name={n.icon} size={22} className="lg:hidden" />
              <span className="hidden lg:inline">{n.label}</span>
            </Link>
          );
        })}
      </nav>
    </header>
  );
}

/** 모바일 하단 메뉴 (PC 에서는 숨긴다) */
export function BottomNav() {
  const path = usePathname();
  return (
    <nav
      aria-label="주 메뉴"
      className="z-30 grid h-[66px] shrink-0 grid-cols-4 border-t border-line bg-surface pb-[env(safe-area-inset-bottom)] lg:hidden"
    >
      {MAIN.map((n) => {
        const on = isOn(path, n.href);
        return (
          <Link
            key={n.href}
            href={n.href}
            aria-current={on ? "page" : undefined}
            className={`flex flex-col items-center justify-center gap-1 text-[14px] ${
              on ? "font-bold text-blue-text" : "font-semibold text-sub"
            }`}
          >
            <Icon name={n.icon} className={on ? "text-blue" : ""} />
            {n.label}
          </Link>
        );
      })}
    </nav>
  );
}
