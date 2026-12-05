import type { Item } from "./types";

/** 비교용 이름: 앞머리의 '[기관]' 꼬리표와 띄어쓰기·문장부호를 걷어 낸다. */
function nameKey(title: string): string {
  return title
    .replace(/^\s*[[(<【][^\])>】]*[\])>】]\s*/, "")
    .toLowerCase()
    .replace(/[^0-9a-z가-힣]/g, "");
}

function overlaps(a: Item, b: Item): boolean {
  if (!a.start_date || !b.start_date) return false;
  return a.start_date <= (b.end_date ?? b.start_date) && b.start_date <= (a.end_date ?? a.start_date);
}

/**
 * 서로 다른 출처가 올린 같은 행사를 화면에서 하나로 합친다 (2026-12-05 베타테스트: 같은 행사가 두 번 보임).
 * 같다고 보는 조건: 같은 지역, 같은 이름, 기간이 겹침, 출처가 다름.
 * 같은 출처 안에서 이름이 같은 것은 회차·장소가 다른 별개 행사일 수 있어 합치지 않는다.
 * 남기는 것: keep 에 든 것(찜한 것) → 공지확인 → 지도 위치가 있는 것 → 먼저 온 것.
 */
export function mergeSame(items: Item[], keep?: Set<string>): Item[] {
  const rank = (it: Item) => (keep?.has(it.id) ? 0 : 4) + (it.verify_level === "confirmed" ? 0 : 2) + (it.place_id ? 0 : 1);
  const groups = new Map<string, Item[]>();
  const drop = new Set<string>();
  for (const it of items) {
    const name = nameKey(it.title);
    if (name.length < 2) continue;
    const key = `${it.region_id}|${name}`;
    const kept = groups.get(key) ?? [];
    const same = kept.findIndex((k) => k.source_id !== it.source_id && overlaps(k, it));
    if (same < 0) kept.push(it);
    else if (rank(it) < rank(kept[same])) {
      drop.add(kept[same].id);
      kept[same] = it;
    } else drop.add(it.id);
    groups.set(key, kept);
  }
  return drop.size ? items.filter((it) => !drop.has(it.id)) : items;
}
