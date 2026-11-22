import { router } from 'expo-router';

import type { ScheduleItem } from './useSchedules';

/** 일정을 눌렀을 때 이동: 안내문 일정은 상세 안내, 직접 입력한 일정은 일정 화면 */
export function openSchedule(item: ScheduleItem) {
  if (item.kind === 'document' && item.planId && item.eventId) {
    router.push(`/result/${item.planId}/event/${item.eventId}`);
  } else if (item.manualId) {
    router.push(`/schedule/${item.manualId}`);
  }
}
