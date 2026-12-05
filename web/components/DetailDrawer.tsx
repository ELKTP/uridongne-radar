"use client";

import type { Item } from "@/lib/types";
import ItemCard from "./ItemCard";

/** 목록 화면들이 함께 쓰는 상세 패널. 휴대전화에서도 왼쪽에서 밀려 나온다. */
export default function DetailDrawer({ item, onClose }: { item: Item | null; onClose: () => void }) {
  return (
    <div
      aria-hidden={!item}
      className={`absolute inset-0 z-20 flex transition-transform duration-200 ${item ? "translate-x-0" : "-translate-x-full"}`}
    >
      <aside
        aria-label="상세"
        className="h-full w-[min(100%-54px,26rem)] overflow-hidden rounded-r-card bg-ground shadow-[1.5px_0_0_var(--color-ink)]"
      >
        {item && <ItemCard item={item} onBack={onClose} />}
      </aside>
      <button type="button" aria-label="상세 닫기" onClick={onClose} className="flex-1 bg-[#8e93a6]/70" />
    </div>
  );
}
