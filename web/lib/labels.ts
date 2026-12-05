import type { Category, Item } from "./types";

export const CATEGORY_LABEL: Record<Category, string> = {
  public_event: "공공 행사",
  benefit: "혜택",
  private_public_space: "민간 행사(공공 공간)",
  private_private_space: "민간 행사(사유 공간)",
};

export const VERIFY_LABEL = { confirmed: "공지확인", unconfirmed: "공지 확인불가" } as const;

export const STATE_LABEL: Record<Item["state"], string> = {
  active: "진행·예정",
  changed: "변경",
  cancelled: "취소",
  expired: "만료",
  hidden: "내림",
};

export const UNKNOWN = "확인되지 않음";

// 주최 측이 제목에 '체험' 같은 낱말을 적은 전시. 내용을 읽고 판단한 것이 아니라 제목의 낱말로만 가른다.
// 그래서 제목에 그런 말이 없는 체험형 전시는 표시되지 않는다 (2026-12-06 사용자 의견으로 넣음).
const HANDS_ON = /체험|몰입형|인터랙티브|참여형|만들기|실감\s*(?:관|형|콘텐츠|미디어)|(?<![A-Za-z])[VA]R(?![A-Za-z])/;
export function isHandsOn(item: Pick<Item, "subtype" | "title">): boolean {
  return /전시/.test(item.subtype ?? "") && HANDS_ON.test(item.title);
}

export function isPrivate(category: Category): boolean {
  return category === "private_public_space" || category === "private_private_space";
}

export const SCOPE_LABEL: Record<string, string> = {
  "seoul-jongno": "종로구",
  seoul: "서울시",
  kr: "전국",
};
