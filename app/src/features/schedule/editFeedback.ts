import { Alert } from 'react-native';
import type { ApplyResult } from '../reminders/reminderStore';

export const CALENDAR_EDIT_NOTE = '휴대폰 달력에 이미 넣은 일정은 달력 앱에서도 따로 수정해 주세요.';

export function showReminderResult(result: ApplyResult) {
  if (result.status !== 'ok') {
    Alert.alert('일정은 수정했어요', '알림을 다시 설정하지 못했어요. 일정 화면에서 알림 설정을 확인해 주세요.');
  } else if (result.skipped > 0) {
    Alert.alert('일정은 수정했어요', '이미 지난 시각의 알림은 제외했어요.');
  }
}
