import { displayGroups } from '../plan/eventDisplay';
import type { ScheduleItem } from './useSchedules';

export function groupSchedules(items: readonly ScheduleItem[]): ScheduleItem[] {
  return displayGroups(items).map(members => members.length === 1 ? members[0] : {
    ...members[0],
    key: `group:${members[0].key}`,
    title: `채혈 검사 ${members.length}개`,
    groupMembers: members,
    linkCandidate: undefined,
    important: members.some(item => item.important)
      ? '검사별 금식·약 안내가 다를 수 있어요. 각 검사의 준비사항을 확인해 주세요.' : null,
    reviewCount: new Set(members.flatMap(item => item.reviewKeys
      ?? Array.from({ length: item.reviewCount }, (_, index) => `${item.key}:review:${index}`))).size,
  });
}
