"use client";

import { daysLeft, formatRange } from "@/lib/dates";
import { CATEGORY_LABEL, UNKNOWN, VERIFY_LABEL, isPrivate } from "@/lib/labels";
import type { Item } from "@/lib/types";

/** 목록의 한 줄. 누르면 상세 카드가 열린다. */
export default function ItemRow({
  item,
  onOpen,
  reasons = [],
}: {
  item: Item;
  onOpen: (item: Item) => void;
  reasons?: string[];
}) {
  const unconfirmed = item.verify_level === "unconfirmed";
  const isBenefit = item.category === "benefit";
  const left = item.apply_end ? daysLeft(item.apply_end) : null;
  const when = isBenefit
    ? item.time_text?.split("\n")[0] ?? UNKNOWN
    : formatRange(item.start_date, item.end_date) || UNKNOWN;

  return (
    <li>
      <button
        type="button"
        onClick={() => onOpen(item)}
        className={`w-full rounded-lg border bg-surface px-3 py-3 text-left hover:bg-paper ${
          unconfirmed ? "border-dashed border-ink" : "border-line"
        }`}
      >
        <p
          className={`text-xs font-semibold ${
            isPrivate(item.category) ? "text-private" : "text-public"
          }`}
        >
          {CATEGORY_LABEL[item.category]}
          {item.subtype && <span className="font-normal text-muted"> · {item.subtype}</span>}
          {unconfirmed && <span className="text-ink"> · {VERIFY_LABEL.unconfirmed}</span>}
        </p>
        <p className="mt-1 font-semibold leading-snug">{item.title}</p>
        {reasons.length > 0 && (
          <p className="mt-1 text-xs font-semibold">
            <span className="rounded border border-ink px-1.5 py-0.5">★ {reasons.join(" · ")}</span>
          </p>
        )}
        <p className="mt-1 line-clamp-1 text-sm text-muted">{when}</p>
        {!isBenefit && item.place_text && (
          <p className="line-clamp-1 text-sm text-muted">{item.place_text}</p>
        )}
        {isBenefit && item.organizer && (
          <p className="line-clamp-1 text-sm text-muted">{item.organizer}</p>
        )}
        {left !== null && left >= 0 && left <= 7 && (
          <p className="mt-1 text-xs font-semibold text-warn">
            신청 마감 {left === 0 ? "오늘" : `${left}일 전`}
          </p>
        )}
      </button>
    </li>
  );
}
