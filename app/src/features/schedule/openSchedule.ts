import { router } from 'expo-router';

import type { ScheduleItem } from './useSchedules';

/**
 * 일정을 눌렀을 때 이동: 안내문 일정은 상세 안내, 직접 입력한 일정은 일정 화면.
 * linked: 안내문을 방금 연결했으면 상세 화면 위쪽에 ‘준비사항을 연결했어요’를 보여 준다.
 */
export function openSchedule(item: ScheduleItem, options?: { linked?: boolean }) {
  const params = options?.linked ? { linked: '1' } : {};
  if (item.groupMembers?.length && item.planId && item.eventId) {
    router.push({ pathname: '/result/[planId]/group/[eventId]', params: { planId: item.planId, eventId: item.eventId } });
    return;
  }
  if (item.kind === 'document' && item.planId && item.eventId) {
    router.push({ pathname: '/result/[planId]/event/[eventId]', params: { planId: item.planId, eventId: item.eventId, ...params } });
  } else if (item.manualId) {
    router.push({ pathname: '/schedule/[id]', params: { id: item.manualId, ...params } });
  }
}
