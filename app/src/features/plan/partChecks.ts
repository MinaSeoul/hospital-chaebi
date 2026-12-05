import { partKey, type GuideEntry, type GuideGroup } from './guideGroups';

/**
 * 조각별 체크. 안내 하나를 여러 조각으로 자르면 조각마다 체크칸을 두되, 저장은 기존 체크 기록과 맞춘다.
 * - 조각이 모두 체크되면 원래 안내 id 하나로 저장한다(일정 카드의 진행률 등 안내 id로 세는 곳이 그대로 동작한다).
 * - 일부만 체크하면 ‘안내id#번호’로 저장한다.
 */
export function partDone(isDone: (id: string) => boolean, itemId: string, index: number): boolean {
  return isDone(itemId) || isDone(partKey(itemId, index));
}

/** 조각 하나를 눌렀을 때 차례로 바꿀 체크 id 목록 */
export function partToggles(isDone: (id: string) => boolean, itemId: string, index: number, count: number): string[] {
  const others = Array.from({ length: count }, (_, k) => k).filter((k) => k !== index);
  if (isDone(itemId)) {
    // 안내 전체가 체크된 상태에서 한 조각을 풀면, 나머지 조각은 체크된 채로 남긴다.
    return [itemId, ...others.map((k) => partKey(itemId, k)).filter((id) => !isDone(id))];
  }
  const key = partKey(itemId, index);
  if (!isDone(key) && others.every((k) => isDone(partKey(itemId, k)))) {
    // 마지막 조각을 체크하면 조각 기록을 지우고 안내 id 하나로 저장한다.
    return [...others.map((k) => partKey(itemId, k)), itemId];
  }
  return [key];
}

/** 상자 안의 한 줄이 체크됐는지 */
export function entryDone(isDone: (id: string) => boolean, entry: GuideEntry): boolean {
  return entry.part ? partDone(isDone, entry.item.id, entry.part.index) : isDone(entry.item.id);
}

/** 체크칸을 두는 줄(준비물)만. 진행률도 이 줄로 센다 */
export function checkEntries(groups: readonly GuideGroup[]): GuideEntry[] {
  return groups.flatMap((g) => g.items.filter((e) => e.bring && !e.info));
}
