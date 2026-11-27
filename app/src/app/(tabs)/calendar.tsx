import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { MonthCalendar } from '../../components/MonthCalendar';
import { Screen } from '../../components/Screen';
import { AddChoiceSheet } from '../../features/schedule/AddChoiceSheet';
import { dateLabel, parseDateKey, todayKey } from '../../features/schedule/dateUtils';
import { openSchedule } from '../../features/schedule/openSchedule';
import { ScheduleRow } from '../../features/schedule/ScheduleRow';
import { useSchedules } from '../../features/schedule/useSchedules';
import { colors, spacing, typo } from '../../theme';

/**
 * 캘린더 탭: 한 달 달력에 일정이 있는 날을 점으로 보여 주고,
 * 날짜를 누르면 그날의 일정을 아래에 보여 준다. 그 날짜로 새 일정을 바로 추가할 수 있다.
 */
export default function CalendarTab() {
  const params = useLocalSearchParams<{ date?: string }>();
  const today = todayKey();
  const { items } = useSchedules();

  const initial = params.date && parseDateKey(params.date) ? params.date : today;
  const [selected, setSelected] = useState(initial);
  const [ym, setYm] = useState(() => {
    const p = parseDateKey(initial)!;
    return { year: p.year, month: p.month };
  });

  // 다른 화면(일정 저장 등)에서 날짜를 지정해 들어오면 그 날짜로 이동한다.
  useEffect(() => {
    const p = params.date ? parseDateKey(params.date) : null;
    if (p && params.date) {
      setSelected(params.date);
      setYm({ year: p.year, month: p.month });
    }
  }, [params.date]);

  const counts = useMemo(() => {
    const out: Record<string, number> = {};
    for (const i of items) if (i.dateKey) out[i.dateKey] = (out[i.dateKey] ?? 0) + 1;
    return out;
  }, [items]);

  const [choosing, setChoosing] = useState(false);
  const dayItems = items.filter((i) => i.dateKey === selected);
  const todayParts = parseDateKey(today)!;
  const away = ym.year !== todayParts.year || ym.month !== todayParts.month || selected !== today;

  const select = (key: string) => {
    setSelected(key);
    const p = parseDateKey(key);
    if (p) setYm({ year: p.year, month: p.month });
  };

  return (
    <Screen>
      <MonthCalendar
        year={ym.year}
        month={ym.month}
        onChangeMonth={setYm}
        selectedKey={selected}
        onSelect={select}
        counts={counts}
        today={today}
      />

      <View style={styles.head}>
        <Text accessibilityRole="header" style={styles.headTitle}>
          {dateLabel(selected)}
          {selected === today ? '  오늘' : ''}
        </Text>
        {away ? (
          <View style={styles.todayButton}>
            <Button label="오늘로" variant="secondary" onPress={() => select(today)} />
          </View>
        ) : null}
      </View>

      {dayItems.length === 0 ? (
        <Card>
          <Text style={styles.empty}>이 날은 일정이 없어요.</Text>
        </Card>
      ) : (
        dayItems.map((item) => (
          <ScheduleRow key={item.key} item={item} showDate={false} onPress={() => openSchedule(item)} />
        ))
      )}

      <Button
        label="＋  이 날 일정 추가"
        variant="outline"
        size="large"
        onPress={() => setChoosing(true)}
        hint="안내문 찍기와 직접 입력 중에서 고를 수 있어요"
      />

      <AddChoiceSheet
        visible={choosing}
        dateText={dateLabel(selected)}
        onClose={() => setChoosing(false)}
        onCamera={() => {
          setChoosing(false);
          router.push('/upload');
        }}
        onManual={() => {
          setChoosing(false);
          router.push({ pathname: '/add', params: { date: selected } });
        }}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  head: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: spacing.sm, paddingHorizontal: 4 },
  headTitle: { flexShrink: 1, fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.text },
  todayButton: { minWidth: 96 },
  empty: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
});
