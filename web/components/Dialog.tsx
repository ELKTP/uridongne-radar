"use client";

import { useEffect, useRef } from "react";
import Icon from "./Icon";

/** 대화상자. 휴대전화에서는 화면 전체, PC 에서는 폭 480 의 상자(뒤는 가림 바탕). Esc 로 닫힌다. */
export default function Dialog({ title, kicker, onClose, children, small = false }: {
  title: string; kicker?: string; onClose: () => void; children: React.ReactNode;
  small?: boolean; // 확인 대화상자처럼 작은 것: 휴대전화에서도 가운데 상자
}) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    const first = box.current?.querySelector<HTMLElement>("[data-autofocus]") ?? box.current;
    first?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      before?.focus();
    };
  }, [onClose]);

  return (
    <div className={`fixed inset-0 z-50 flex items-center justify-center bg-ink/45 ${small ? "p-4" : "md:p-6"}`} onClick={onClose}>
      <div
        ref={box}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
        className={
          small
            ? "w-full max-w-[400px] rounded-card bg-surface p-5 shadow-hard-soft outline-none ring-[1.5px] ring-ink"
            : "flex h-full w-full flex-col bg-ground outline-none md:h-auto md:max-h-[86vh] md:w-[480px] md:overflow-hidden md:rounded-card md:shadow-hard-soft md:ring-[1.5px] md:ring-ink"
        }
      >
        {small ? (
          <>
            <h2 className="text-[20px] font-extrabold">{title}</h2>
            {children}
          </>
        ) : (
          <>
            <div className="flex shrink-0 items-center gap-3 border-b-[1.5px] border-ink bg-surface px-4 py-3">
              <button type="button" onClick={onClose} aria-label="닫기" className="grid h-11 w-11 shrink-0 place-items-center rounded-control bg-chip md:order-last">
                <Icon name="back" size={22} className="md:hidden" />
                <Icon name="close" size={22} className="hidden md:block" />
              </button>
              <div className="min-w-0 flex-1">
                {kicker && <p className="text-[14px] text-sub">{kicker}</p>}
                <h2 className="text-[22px] font-extrabold tracking-[-0.5px]">{title}</h2>
              </div>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto p-4 md:p-5">{children}</div>
          </>
        )}
      </div>
    </div>
  );
}
