import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { Button } from '../components/Button';
import { MonthCalendar } from '../components/MonthCalendar';
import { Screen } from '../components/Screen';
import { SectionTitle } from '../components/SectionTitle';
import { TextField } from '../components/TextField';
import { TimePicker, type TimeValue } from '../components/TimePicker';
import { dateLabel, parseDateKey, todayKey } from '../features/schedule/dateUtils';
import { addManual } from '../features/schedule/scheduleStore';
import { colors, radius, spacing, typo } from '../theme';

/**
 * 일정 직접 입력: 이름 → 날짜(달력에서 누르기) → 시간(버튼으로 고르기) → 장소·메모(선택).
 * 안내문 없이도 병원 일정을 넣을 수 있다. 이름과 날짜만 있으면 저장할 수 있다.
 */
export default function AddScheduleScreen() {
  const params = useLocalSearchParams<{ date?: string }>();
  const today = todayKey();
  const initial = params.date && parseDateKey(params.date) ? params.date : today;

  const [title, setTitle] = useState('');
  const [place, setPlace] = useState('');
  const [memo, setMemo] = useState('');
  const [dateKey, setDateKey] = useState(initial);
  const [time, setTime] = useState<TimeValue>(null);
  const [ym, setYm] = useState(() => {
    const p = parseDateKey(initial)!;
    return { year: p.year, month: p.month };
  });

  const canSave = title.trim().length > 0;

  const save = () => {
    if (!canSave) return;
    addManual({
      dateKey,
      time,
      title: title.trim(),
      place: place.trim() || null,
      memo: memo.trim() || null,
    });
    router.navigate({ pathname: '/calendar', params: { date: dateKey } });
  };

  return (
    <Screen
      footer={
        <>
          <Button label="일정 저장" size="large" disabled={!canSave} onPress={save} hint={canSave ? undefined : '일정 이름을 먼저 써 주세요'} />
          <Button label="취소" variant="outline" size="large" onPress={() => router.back()} />
        </>
      }
    >
      <TextField label="일정 이름" value={title} onChangeText={setTitle} placeholder="예: 소화기내과 진료" required />

      <SectionTitle>날짜</SectionTitle>
      <View style={styles.picked} accessibilityLiveRegion="polite">
        <Text style={styles.pickedText}>{dateLabel(dateKey)}</Text>
      </View>
      <MonthCalendar
        year={ym.year}
        month={ym.month}
        onChangeMonth={setYm}
        selectedKey={dateKey}
        onSelect={setDateKey}
        today={today}
      />

      <SectionTitle>시간</SectionTitle>
      <TimePicker value={time} onChange={setTime} />

      <View style={styles.optional}>
        <TextField label="병원·장소" value={place} onChangeText={setPlace} placeholder="예: 본관 2층 소화기내시경실" />
        <TextField label="메모" value={memo} onChangeText={setMemo} placeholder="예: 전날 밤 9시부터 금식" multiline maxLength={300} />
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  picked: { padding: 14, borderRadius: radius.button, backgroundColor: colors.primarySoft },
  pickedText: { fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '800', color: colors.primary },
  optional: { gap: spacing.md, marginTop: spacing.sm },
});
