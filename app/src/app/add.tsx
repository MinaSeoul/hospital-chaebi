import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Alert, BackHandler, View } from 'react-native';
import { AppText as Text } from '../components/AppText';

import { Button } from '../components/Button';
import { Screen } from '../components/Screen';
import { ScheduleDateField } from '../components/ScheduleDateField';
import { SectionTitle } from '../components/SectionTitle';
import { TextField } from '../components/TextField';
import { TimePicker, type TimeValue } from '../components/TimePicker';
import { todayKey } from '../features/schedule/dateUtils';
import { addManual, updateManual, useScheduleStore, type ManualSchedule } from '../features/schedule/scheduleStore';
import { validDate } from '../features/schedule/manualSchedule';
import { CALENDAR_EDIT_NOTE, showReminderResult } from '../features/schedule/editFeedback';
import { colors, spacing, typo } from '../theme';

export default function AddScheduleScreen() {
  const { date, id, guide, hospital } = useLocalSearchParams<{ date?: string; id?: string; guide?: string; hospital?: string }>();
  const { manual, hydrated } = useScheduleStore();
  const item = manual.find(value => value.id === id);
  if (id && !hydrated) return <Screen><Text>일정을 불러오고 있어요.</Text></Screen>;
  if (id && !item) return <Screen>
    <Text>이 일정을 찾을 수 없어요.</Text>
    <Button label="돌아가기" onPress={() => router.back()} />
  </Screen>;
  return <ScheduleForm key={id ?? 'new'} item={item} guide={guide} hospital={hospital} initialDate={date && validDate(date) ? date : guide || hospital !== undefined ? '' : todayKey()} />;
}

function ScheduleForm({ item, initialDate, guide, hospital }: { guide?: string; hospital?: string; item?: ManualSchedule; initialDate: string }) {
  const [title, setTitle] = useState(item?.title ?? (guide ? '병원 방문' : ''));
  const [place, setPlace] = useState(item?.place ?? hospital ?? '');
  const [memo, setMemo] = useState(item?.memo ?? '');
  const [dateKey, setDateKey] = useState(item?.dateKey ?? initialDate);
  const [time, setTime] = useState<TimeValue>(item?.time ?? null);
  const [saving, setSaving] = useState(false);
  const saveLock = useRef(false);
  useEffect(() => {
    if (!saving) return;
    const subscription = BackHandler.addEventListener('hardwareBackPress', () => true);
    return () => subscription.remove();
  }, [saving]);

  const save = async () => {
    if (saveLock.current || !title.trim() || !validDate(dateKey)) return;
    saveLock.current = true;
    setSaving(true);
    const input = { title, place: place.trim() || null, memo: memo.trim() || null, dateKey, time };
    try {
      if (item) {
        const result = await updateManual(item.id, input);
        router.back();
        showReminderResult(result);
      } else {
        const newId = addManual({ ...input, title: title.trim() }, guide);
        if (guide) { router.replace(`/schedule/${newId}`); return; }
        router.navigate({ pathname: '/calendar', params: { date: dateKey } });
      }
    } catch (error) {
      saveLock.current = false;
      setSaving(false);
      Alert.alert('저장하지 못했어요', error instanceof Error ? error.message : '다시 시도해 주세요.');
    }
  };

  return <Screen footer={<>
    <Button label={saving ? '저장하고 있어요' : item ? '수정한 일정 저장' : '일정 저장'}
      size="large" disabled={saving || !title.trim() || !validDate(dateKey)} onPress={() => void save()} />
    <Button label="취소" variant="outline" size="large" disabled={saving} onPress={() => router.back()} />
  </>}>
    <Stack.Screen options={{ title: item ? '일정 수정' : '일정 직접 입력', gestureEnabled: !saving, headerBackVisible: !saving }} />
    <View collapsable={false} pointerEvents={saving ? 'none' : 'auto'} style={{ gap: spacing.md }}>
      <TextField label="일정 이름" value={title} onChangeText={setTitle} placeholder="예: 소화기내과 진료" required />
      <ScheduleDateField value={dateKey} onChange={setDateKey} />
      <SectionTitle>시간</SectionTitle>
      <TimePicker value={time} onChange={setTime} />
      <TextField label="병원·장소" value={place} onChangeText={setPlace} placeholder="예: 본관 2층" />
      <TextField label="메모" value={memo} onChangeText={setMemo} multiline maxLength={300} />
      {item ? <Text style={{ ...typo.small, color: colors.textSub }}>{CALENDAR_EDIT_NOTE}</Text> : null}
    </View>
  </Screen>;
}
