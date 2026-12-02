"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { setRegion, useRegion } from "@/lib/region";

const NAV: { href: string; label: string; short?: string }[] = [
  { href: "/", label: "지도" },
  { href: "/benefits", label: "혜택" },
  { href: "/past", label: "지난 행사", short: "지난" },
  { href: "/about", label: "서비스 안내", short: "안내" },
  { href: "/me", label: "내 정보", short: "내 정보" },
];

export default function Header() {
  const path = usePathname();
  const router = useRouter();
  const view = useRegion();
  return (
    <header className="z-30 flex shrink-0 items-center gap-2 border-b border-line bg-surface px-2.5 py-2 sm:gap-3 sm:px-5">
      <Link href="/" className="shrink-0 text-[15px] font-bold tracking-tight sm:text-lg">
        우리동네레이다
      </Link>
      <select
        aria-label="지역 선택"
        value={view.id}
        onChange={(e) => (e.target.value === "+" ? router.push("/me") : setRegion(e.target.value))}
        className="min-w-0 max-w-[9.5rem] shrink rounded-md border border-line bg-surface px-1 py-1 text-[13px] sm:px-2 sm:text-sm"
      >
        {!view.options.some((o) => o.id === view.id) && <option value={view.id}>{view.label}</option>}
        {view.options.map((o) => (
          <option key={o.id} value={o.id}>
            {o.name}
          </option>
        ))}
        {view.limited && <option value="+">＋ 관심 지역 추가</option>}
      </select>
      <nav className="ml-auto flex items-center gap-0.5 text-[13px] sm:gap-1 sm:text-sm" aria-label="주 메뉴">
        {NAV.map((n) => {
          const on = n.href === "/" ? path === "/" : path.startsWith(n.href);
          return (
            <Link
              key={n.href}
              href={n.href}
              aria-current={on ? "page" : undefined}
              className={`whitespace-nowrap rounded-md px-1.5 py-1.5 sm:px-2.5 ${
                on ? "bg-ink font-semibold text-white" : "text-ink hover:bg-paper"
              }`}
            >
              <span className="sm:hidden">{n.short ?? n.label}</span>
              <span className="hidden sm:inline">{n.label}</span>
            </Link>
          );
        })}
      </nav>
    </header>
  );
}
