import { useEffect, useMemo, useState } from 'react';
import { AppState } from 'react-native';

import { useSchedules } from '../schedule/useSchedules';
import { useSettings, useSettingsLoaded } from '../settings/settingsStore';
import { syncReminders, useMutedReminderKeys } from './reminderStore';
import type { SyncTarget } from './reminderSyncRules';

/**
 * 저장한 일정의 알림을 설정 탭에서 정한 시점에 자동으로 맞춘다. 화면 없이 앱이 켜져 있는 동안 계속 돈다.
 * 일정을 저장하거나 날짜·시간이 바뀌거나, 설정 탭의 알림 시점을 바꾸거나, 일정 상세에서 알림을 켜고 끄면 다시 맞춘다.
 * 알림 허용을 처음 묻는 것도 알림을 만들 일정이 처음 생길 때다. 휴대폰 설정에서 알림을 켜고 돌아오면 다시 시도한다.
 */
export function ReminderSync() {
  const { items, hydrated } = useSchedules();
  const { reminderOffsets } = useSettings();
  const settingsLoaded = useSettingsLoaded();
  const muted = useMutedReminderKeys();
  const [resume, setResume] = useState(0);

  useEffect(() => {
    const subscription = AppState.addEventListener('change', state => { if (state === 'active') setResume(n => n + 1); });
    return () => subscription.remove();
  }, []);

  const targets = useMemo<SyncTarget[]>(
    () => items.flatMap(item => item.reminder ? [{ key: item.key, result: item.reminder.result, route: item.reminder.route }] : []),
    [items],
  );

  useEffect(() => {
    if (!hydrated || !settingsLoaded) return;
    void syncReminders(targets, reminderOffsets);
  }, [targets, reminderOffsets, muted, hydrated, settingsLoaded, resume]);

  return null;
}
