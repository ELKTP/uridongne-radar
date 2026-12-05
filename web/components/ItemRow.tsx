"use client";

import { StarSticker } from "./Icon";
import { daysLeft, formatRange } from "@/lib/dates";
import { UNKNOWN } from "@/lib/labels";
import type { Item } from "@/lib/types";
import { Badge, ItemBadges, Poster, statusOf } from "./ui";

/** 목록의 카드 한 장. 누르면 상세가 열린다. '공지 확인불가'는 점선 테두리로도 구별한다. */
export default function ItemRow({
  item,
  onOpen,
  reasons = [],
  selected = false,
}: {
  item: Item;
  onOpen: (item: Item) => void;
  reasons?: string[];
  selected?: boolean;
}) {
  const unconfirmed = item.verify_level === "unconfirmed";
  const isBenefit = item.category === "benefit";
  const left = item.apply_end ? daysLeft(item.apply_end) : null;
  const frame = selected
    ? "rounded-control shadow-[inset_0_0_0_1.5px_var(--color-ink),4px_4px_0_var(--color-blue)]"
    : unconfirmed
      ? "rounded-card outline-dashed outline-[1.5px] -outline-offset-1 outline-ink"
      : "rounded-card";

  if (isBenefit) {
    const deadline = item.apply_end ? `${formatRange(null, item.apply_end).replace("~ ", "")}까지` : item.time_text?.split("\n")[0];
    return (
      <li>
        <button type="button" onClick={() => onOpen(item)} className={`block w-full bg-surface p-4 text-left ${frame}`}>
          <p className="text-[17px] font-bold leading-[1.3] tracking-[-0.3px]">{item.title}</p>
          <p className="mt-1 line-clamp-2 text-[15px] text-meta">{item.target_text ?? item.organizer ?? UNKNOWN}</p>
          {item.cost_text && <p className="mt-2 line-clamp-1 text-[16px] font-bold">{item.cost_text}</p>}
          {reasons.length > 0 && (
            <p className="mt-2">
              <Badge tone="mine" wrap>
              <StarSticker size={14} className="mr-1" />
              {reasons.join(" · ")}
            </Badge>
            </p>
          )}
          <span className="mt-3 flex flex-wrap items-center gap-2 border-t-2 border-dashed border-dash pt-3">
            <ItemBadges item={item} />
            <span className="ml-auto text-[14px] font-semibold text-ink">
              {left !== null && left >= 0 && left <= 7 ? `마감 ${left === 0 ? "오늘" : `${left}일 전`}` : (deadline ?? "기한 " + UNKNOWN)}
            </span>
          </span>
        </button>
      </li>
    );
  }

  const status = statusOf(item);
  return (
    <li>
      <button type="button" onClick={() => onOpen(item)} className={`flex w-full gap-3 bg-surface p-2.5 text-left ${frame}`}>
        <Poster item={item} past={status?.tone === "past"} className="h-[104px] w-[84px]" />
        <span className="min-w-0 flex-1 py-0.5">
          {status && <Badge tone={status.tone}>{status.label}</Badge>}
          <span className="mt-1 block text-[17px] font-bold leading-[1.3] tracking-[-0.3px]">{item.title}</span>
          <span className="mt-0.5 block line-clamp-1 text-[15px] text-meta">
            {formatRange(item.start_date, item.end_date) || UNKNOWN}
          </span>
          {item.place_text && <span className="block line-clamp-1 text-[15px] text-meta">{item.place_text}</span>}
          <span className="mt-1.5 block">
            <ItemBadges item={item} />
          </span>
          {reasons.length > 0 && (
            <span className="mt-1.5 block">
              <Badge tone="mine" wrap>
              <StarSticker size={14} className="mr-1" />
              {reasons.join(" · ")}
            </Badge>
            </span>
          )}
        </span>
      </button>
    </li>
  );
}
