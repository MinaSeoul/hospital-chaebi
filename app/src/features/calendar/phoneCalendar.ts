import * as Calendar from 'expo-calendar/legacy';
import { Platform } from 'react-native';

import { toDates, type PhoneEventDraft } from './phoneEventDraft';

/**
 * 휴대폰 달력(안드로이드·iOS)에 일정 넣기.
 * 앱이 달력에 몰래 쓰지 않고, 기기가 제공하는 "일정 추가 화면"을 열어 사용자가 내용을 확인하고 직접 저장하게 한다.
 *  - iOS: 시스템 일정 편집 화면(EventKitUI). 저장 여부(saved/canceled)를 알 수 있다.
 *  - 안드로이드: 달력 앱의 일정 추가 화면(Intent). 저장 여부는 알 수 없어 항상 "done"으로만 돌아온다.
 */
export type PhoneCalendarOutcome =
  /** iOS에서 저장을 눌렀다 */
  | 'saved'
  /** 저장하지 않고 닫았다 */
  | 'canceled'
  /** 안드로이드: 달력 화면이 열렸다. 저장했는지는 알 수 없다 */
  | 'opened'
  /** 웹처럼 휴대폰 달력을 쓸 수 없는 환경 */
  | 'unsupported'
  /** 달력 앱을 열지 못했다 */
  | 'error';

export async function addToPhoneCalendar(draft: PhoneEventDraft): Promise<PhoneCalendarOutcome> {
  if (Platform.OS !== 'ios' && Platform.OS !== 'android') return 'unsupported';

  const dates = toDates(draft);
  if (!dates) return 'error';

  try {
    // iOS: 권한이 있어야 저장 결과(일정 번호)를 받을 수 있다. 거절해도 시스템 화면은 열 수 있다.
    if (Platform.OS === 'ios') {
      try {
        const current = await Calendar.getCalendarPermissionsAsync();
        if (current.status !== 'granted') await Calendar.requestCalendarPermissionsAsync();
      } catch {
        // 권한 확인에 실패해도 계속한다.
      }
    }

    const result = await Calendar.createEventInCalendarAsync({
      title: draft.title,
      startDate: dates.start,
      endDate: dates.end,
      allDay: dates.allDay,
      ...(draft.location ? { location: draft.location } : {}),
      ...(draft.notes ? { notes: draft.notes } : {}),
    });

    if (result.action === 'saved') return 'saved';
    if (result.action === 'canceled' || result.action === 'deleted') return 'canceled';
    return Platform.OS === 'android' ? 'opened' : 'saved';
  } catch {
    return 'error';
  }
}
