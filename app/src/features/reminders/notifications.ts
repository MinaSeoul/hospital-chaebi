import * as Notifications from 'expo-notifications';
import { Platform } from 'react-native';

import type { PlannedReminder } from './reminderPlan';

/**
 * 휴대폰 알림(로컬 알림) 호출을 한곳에 모았다. 서버 없이 기기에서 정해진 시각에 울린다.
 * 안드로이드·iOS에서 동작하고, 웹에서는 지원하지 않는다.
 */
export const REMINDER_CHANNEL = 'reminders';

// 앱이 열려 있을 때도 알림이 화면 위에 보이고 소리가 나도록 한다.
if (Platform.OS === 'ios' || Platform.OS === 'android') {
  Notifications.setNotificationHandler({
    handleNotification: async () => ({
      shouldShowBanner: true,
      shouldShowList: true,
      shouldPlaySound: true,
      shouldSetBadge: false,
    }),
  });
}

export const notificationsSupported = Platform.OS === 'ios' || Platform.OS === 'android';

/** 알림 권한을 확인하고, 아직 묻지 않았다면 한 번 묻는다. 허용되면 true. */
export async function ensurePermission(): Promise<boolean> {
  const current = await Notifications.getPermissionsAsync();
  if (current.granted) return true;
  if (!current.canAskAgain) return false;
  const asked = await Notifications.requestPermissionsAsync();
  return asked.granted;
}

/** 알림 권한 상태를 묻지 않고 확인만 한다. (설정 화면용) */
export async function notificationPermission(): Promise<'granted' | 'denied' | 'undetermined' | 'unsupported'> {
  if (!notificationsSupported) return 'unsupported';
  const current = await Notifications.getPermissionsAsync();
  if (current.granted) return 'granted';
  return current.canAskAgain ? 'undetermined' : 'denied';
}

/** 안드로이드는 알림 채널이 있어야 알림이 보인다. */
export async function ensureChannel(): Promise<void> {
  if (Platform.OS !== 'android') return;
  await Notifications.setNotificationChannelAsync(REMINDER_CHANNEL, {
    name: '병원 일정 알림',
    importance: Notifications.AndroidImportance.HIGH,
    vibrationPattern: [0, 250, 250, 250],
  });
}

/** 정해진 시각에 한 번 울리는 알림을 예약하고, 취소할 때 쓸 번호를 돌려준다. */
export async function scheduleReminder(reminder: PlannedReminder, route: string): Promise<string> {
  return Notifications.scheduleNotificationAsync({
    content: {
      title: reminder.title,
      body: reminder.body,
      data: { route },
      sound: 'default',
    },
    trigger: {
      type: Notifications.SchedulableTriggerInputTypes.DATE,
      date: reminder.fireAt,
      channelId: REMINDER_CHANNEL,
    },
  });
}

export async function cancelReminder(id: string, strict = false): Promise<void> {
  try {
    await Notifications.cancelScheduledNotificationAsync(id);
  } catch (error) {
    if (strict) throw error;
  }
}
