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

export function isPrivate(category: Category): boolean {
  return category === "private_public_space" || category === "private_private_space";
}

export const SCOPE_LABEL: Record<string, string> = {
  "seoul-jongno": "종로구",
  seoul: "서울시",
  kr: "전국",
};
