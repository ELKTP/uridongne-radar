"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import Icon, { Logo, StarSticker, type IconName } from "@/components/Icon";
import SearchDialog from "@/components/SearchDialog";
import { MINE, REGION_OPEN, setRegion, shortName, useRegion } from "@/lib/region";

// 메뉴의 위계 (2026-12-06 3차 베타테스트: 일곱 개가 한 줄에 나란해 빽빽하고 시선이 흩어진다는 의견)
// - 핵심 탐색: 지도·캘린더·혜택. PC 는 머리글 왼쪽에, 모바일은 화면 아래에 둔다.
// - 개인·안내: 관심 스팟·안내·내 정보. 머리글 오른쪽에 조용하게 둔다 (모바일의 관심 스팟은 아래 메뉴의 넷째 칸).
// - 지난 행사는 캘린더 안의 탭으로 옮겼다 (주소 /past 는 그대로).
type Menu = { href: string; label: string; icon: IconName; on: string; also?: string };
const CORE: Menu[] = [
  { href: "/", label: "지도", icon: "map", on: "bg-blue-soft text-blue-text" },
  { href: "/calendar", label: "캘린더", icon: "calendar", on: "bg-butter text-ink", also: "/past" },
  { href: "/benefits", label: "혜택", icon: "gift", on: "bg-ink text-white" },
];
const SPOTS: Menu = { href: "/spots", label: "관심 스팟", icon: "star", on: "bg-blue text-white" };

function isOn(path: string, menu: Pick<Menu, "href" | "also">) {
  if (menu.href === "/") return path === "/";
  return path.startsWith(menu.href) || Boolean(menu.also && path.startsWith(menu.also));
}

/** 머리글의 지역 선택: 단추를 누르면 바로 아래에 목록이 펼쳐진다. */
function RegionSelect() {
  const view = useRegion();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const [q, setQ] = useState("");
  const home = view.limited ? view.mine[0] : null;
  // 지역이 많을 때(로그인 전에는 수도권 전체)는 시·도별로 묶고 이름으로 찾게 한다. 서울이 맨 앞.
  const long = view.options.length > 12;
  const word = q.trim();
  const rows = view.options.filter((o) => !word || o.name.includes(word));
  const PROVINCES = ["서울", "경기", "인천"];
  const groups = long
    ? [
        ...PROVINCES.map((p) => ({
          label: p,
          rows: rows.filter((o) => o.name.startsWith(`${p} `)),
        })),
        {
          label: "그 밖",
          rows: rows.filter(
            (o) => !PROVINCES.some((p) => o.name.startsWith(`${p} `)),
          ),
        },
      ].filter((g) => g.rows.length)
    : [{ label: "", rows }];

  // 열면 지금 고른 지역이 보이는 자리에서 시작한다.
  useEffect(() => {
    const box = list.current;
    const on = open
      ? box?.querySelector<HTMLElement>('[aria-selected="true"]')
      : null;
    if (box && on)
      box.scrollTop = on.offsetTop - box.clientHeight / 2 + on.clientHeight / 2;
  }, [open]);
  const current =
    view.options.find((o) => o.id === view.id)?.name.replace(" (시범)", "") ??
    (view.all.length ? view.label : "지역");
  const head = PROVINCES.find((p) => current.startsWith(`${p} `));

  // 지도 화면의 '지역 고르기' 단추를 누르면 이 목록을 편다.
  useEffect(() => {
    const show = () => {
      setQ("");
      setOpen(true);
    };
    window.addEventListener(REGION_OPEN, show);
    return () => window.removeEventListener(REGION_OPEN, show);
  }, []);

  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) =>
      !box.current?.contains(e.target as Node) && setOpen(false);
    const key = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("pointerdown", away);
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("pointerdown", away);
      window.removeEventListener("keydown", key);
    };
  }, [open]);

  return (
    <div ref={box} className="relative min-w-0">
      <button
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={`지역 선택, 지금 ${current}`}
        onClick={() => {
          setQ("");
          setOpen(!open);
        }}
        className={`flex h-11 max-w-full items-center gap-1.5 rounded-control px-3 text-[16px] font-bold ${
          open
            ? "bg-surface shadow-[inset_0_0_0_1.5px_var(--color-ink)]"
            : "bg-chip"
        }`}
      >
        <Icon name="map" size={20} className="shrink-0 text-blue" />
        <span className="truncate">
          {/* 좁은 화면(360px 안팎)에서는 '서울 '·'경기 ' 를 빼고 구·시 이름만 보인다. */}
          {head && <span className="max-[379px]:hidden">{head} </span>}
          {head ? current.slice(head.length + 1) : current}
        </span>
        <Icon
          name="chevron"
          size={18}
          className={`shrink-0 ${open ? "rotate-180" : ""}`}
        />
      </button>
      {open && (
        <div className="absolute left-0 top-full z-40 mt-1.5 w-[264px] rounded-control bg-surface p-1.5 shadow-hard-soft ring-[1.5px] ring-ink lg:w-[280px]">
          {long && (
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="지역 이름 찾기"
              aria-label="지역 이름 찾기"
              className="field mb-1.5 w-full"
            />
          )}
          <ul
            ref={list}
            role="listbox"
            aria-label="지역"
            className="relative max-h-[52vh] overflow-y-auto"
          >
            {rows.length === 0 && (
              <li className="px-3 py-3 text-[15px] text-meta">
                그런 이름의 지역이 없어요
              </li>
            )}
            {groups.flatMap((g) => [
              ...(g.label
                ? [
                    <li
                      key={`g-${g.label}`}
                      role="presentation"
                      className="sticky top-0 z-10 bg-surface px-3 py-1.5 text-[13px] font-bold text-sub"
                    >
                      {g.label}
                    </li>,
                  ]
                : []),
              ...g.rows.map((o) => {
                const on = o.id === view.id;
                return (
                  <li key={o.id} role="option" aria-selected={on}>
                    <button
                      type="button"
                      onClick={() => {
                        setRegion(o.id);
                        setOpen(false);
                      }}
                      className={`flex min-h-12 w-full items-center gap-2 rounded-tag px-3 py-1.5 text-left text-[16px] ${
                        on
                          ? "bg-blue-soft font-bold text-blue-text"
                          : "font-semibold hover:bg-chip"
                      }`}
                    >
                      <span className="min-w-0 flex-1">
                        {long ? shortName(o.name) : o.name}
                        {o.id === MINE && (
                          <span className="block text-[13px] font-normal text-sub">
                            거주 지역과 관심 지역 {view.mine.length - 1}곳
                          </span>
                        )}
                      </span>
                      {o.id === home && (
                        <span className="rounded-tag bg-chip px-1.5 py-0.5 text-[13px] font-semibold text-meta">
                          거주
                        </span>
                      )}
                      {view.browsing && o.id === view.id && (
                        <span className="rounded-tag bg-surface px-1.5 py-0.5 text-[13px] font-semibold text-meta">
                          둘러보는 중
                        </span>
                      )}
                      {on && <Icon name="check" size={20} />}
                    </button>
                  </li>
                );
              }),
            ])}
          </ul>
          {view.limited && (
            <label className="mt-1.5 block border-t border-line px-1.5 pt-2">
              <span className="block px-1.5 text-[13px] text-sub">
                내 지역이 아닌 곳도 잠깐 볼 수 있어요
              </span>
              <select
                aria-label="다른 지역 둘러보기"
                value=""
                onChange={(e) => {
                  if (!e.target.value) return;
                  setRegion(e.target.value);
                  setOpen(false);
                }}
                className="field mt-1 w-full"
              >
                <option value="">다른 지역 둘러보기</option>
                {view.all
                  .filter((r) => !view.mine.includes(r.id))
                  .map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.name}
                    </option>
                  ))}
              </select>
            </label>
          )}
          <Link
            href={view.limited ? "/me#regions" : "/me"}
            onClick={() => setOpen(false)}
            className="mt-1.5 flex h-12 items-center border-t border-line px-3 text-[15px] font-semibold text-meta"
          >
            <span className="flex-1">
              {view.limited ? "관심 지역 바꾸기" : "내 지역 정하기"}
            </span>
            <Icon name="arrow" size={18} />
          </Link>
        </div>
      )}
    </div>
  );
}

export default function Header() {
  const path = usePathname();
  const me = isOn(path, { href: "/me" });
  const about = isOn(path, { href: "/about" });
  const spots = isOn(path, SPOTS);
  const [finding, setFinding] = useState(false);
  const closeFinder = useCallback(() => setFinding(false), []);
  const side = "flex h-11 items-center justify-center rounded-control text-[16px]";
  return (
    <header className="z-30 flex shrink-0 flex-nowrap items-center md:flex-wrap gap-x-2 gap-y-1 border-b-[1.5px] border-ink bg-surface px-3 py-2 md:px-5 lg:gap-x-4 lg:px-6">
      <Link
        href="/"
        className="-m-2 flex shrink-0 items-center gap-2 p-2"
        aria-label="우리동네레이다 첫 화면"
        title="우리동네레이다"
      >
        <Logo />
        <span className="hidden font-print text-[20px] font-black tracking-tight md:inline lg:text-[22px]">
          우리동네레이다
        </span>
      </Link>
      <RegionSelect />

      {/* 핵심 탐색. 태블릿에서는 둘째 줄로 내려간다 */}
      <nav
        className="order-last hidden w-full items-center gap-1 md:flex lg:order-none lg:ml-2 lg:w-auto"
        aria-label="주 메뉴"
      >
        {CORE.map((n) => {
          const on = isOn(path, n);
          return (
            <Link
              key={n.href}
              href={n.href}
              aria-current={on ? "page" : undefined}
              className={`flex h-11 items-center rounded-control px-4 text-[16px] ${
                on
                  ? `font-bold ${n.on}`
                  : "font-semibold text-ink hover:bg-chip"
              }`}
            >
              {n.label}
            </Link>
          );
        })}
      </nav>

      {/* 찾기와 개인·안내 영역 */}
      <nav className="ml-auto flex shrink-0 items-center gap-1.5 whitespace-nowrap" aria-label="찾기와 내 메뉴">
        <button
          type="button"
          onClick={() => setFinding(true)}
          aria-label="행사 찾기"
          aria-haspopup="dialog"
          title="행사를 이름이나 장소로 찾기"
          className={`${side} min-w-11 gap-1.5 bg-chip font-semibold text-ink xl:px-3.5`}
        >
          <Icon name="search" size={22} />
          <span className="hidden xl:inline">행사 찾기</span>
        </button>
        <Link
          href={SPOTS.href}
          aria-current={spots ? "page" : undefined}
          className={`${side} hidden gap-1 px-3 md:flex ${
            spots ? `font-bold ${SPOTS.on}` : "font-semibold text-ink hover:bg-chip"
          }`}
        >
          <StarSticker size={18} />
          {SPOTS.label}
        </Link>
        <Link
          href="/about"
          aria-current={about ? "page" : undefined}
          aria-label="안내"
          className={`${side} min-w-11 md:px-3 ${
            about
              ? "bg-ink font-bold text-white"
              : "bg-chip font-semibold text-ink md:bg-transparent md:hover:bg-chip"
          }`}
        >
          <Icon name="info" size={22} className="md:hidden" />
          <span className="hidden md:inline">안내</span>
        </Link>
        <Link
          href="/me"
          aria-current={me ? "page" : undefined}
          aria-label="내 정보"
          className={`flex h-11 min-w-11 items-center justify-center rounded-control bg-chip md:bg-surface md:px-3.5 md:text-[16px] ${
            me
              ? "font-bold shadow-[inset_0_0_0_1.5px_var(--color-ink)]"
              : "font-semibold md:shadow-[inset_0_0_0_1px_var(--color-input-line)]"
          }`}
        >
          <Icon name="user" size={22} className="md:hidden" />
          <span className="hidden md:inline">내 정보</span>
        </Link>
      </nav>
      {/* 머리글은 제 층(z-30)에 갇혀 있어, 대화상자는 body 에 바로 붙여야 아래 메뉴 위에 뜬다. */}
      {finding && createPortal(<SearchDialog onClose={closeFinder} />, document.body)}
    </header>
  );
}

/** 모바일 하단 메뉴 (PC 에서는 숨긴다): 핵심 탐색 셋 + 관심 스팟 */
export function BottomNav() {
  const path = usePathname();
  return (
    <nav
      aria-label="주 메뉴"
      className="z-30 grid h-[66px] shrink-0 grid-cols-4 border-t border-line bg-surface pb-[env(safe-area-inset-bottom)] md:hidden"
    >
      {[...CORE, SPOTS].map((n) => {
        const on = isOn(path, n);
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
