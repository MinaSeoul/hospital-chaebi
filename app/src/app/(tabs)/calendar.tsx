import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { Icon } from '../../components/Icon';
import { MonthCalendar } from '../../components/MonthCalendar';
import { Screen } from '../../components/Screen';
import { AddChoiceSheet } from '../../features/schedule/AddChoiceSheet';
import { dateLabel, parseDateKey, todayKey } from '../../features/schedule/dateUtils';
import { openSchedule } from '../../features/schedule/openSchedule';
import { ScheduleRow } from '../../features/schedule/ScheduleRow';
import { useSchedules } from '../../features/schedule/useSchedules';
import { colors, radius, spacing, typo } from '../../theme';

/**
 * 캘린더 탭: 한 달 달력에 일정이 있는 날을 점으로 보여 주고,
 * 날짜를 누르면 그날의 일정을 아래에 보여 준다. 그 날짜로 새 일정을 바로 추가할 수 있다.
 */
export default function CalendarTab() {
  const params = useLocalSearchParams<{ date?: string }>();
  const today = todayKey();
  const { displayItems: items } = useSchedules();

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

  const { counts, labels } = useMemo(() => {
    const out: Record<string, number> = {};
    const kinds: Record<string, string> = {};
    for (const i of items) {
      if (!i.dateKey) continue;
      out[i.dateKey] = (out[i.dateKey] ?? 0) + (i.groupMembers?.length ?? 1);
      // 같은 날 종류가 섞이면 ‘일정’으로 묶어 보여 준다.
      kinds[i.dateKey] = kinds[i.dateKey] && kinds[i.dateKey] !== i.kindLabel ? '일정' : i.kindLabel;
    }
    return { counts: out, labels: kinds };
  }, [items]);

  const [choosing, setChoosing] = useState(false);
  const dayItems = items.filter((i) => i.dateKey === selected);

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
        labels={labels}
        today={today}
        onToday={() => select(today)}
      />

      <View style={styles.head}>
        <Icon name="event-available" size={26} />
        <Text accessibilityRole="header" style={styles.headTitle}>
          {dateLabel(selected)}
          {selected === today ? ' · 오늘' : ''}
        </Text>
        <Text style={styles.headCount}>항목 {counts[selected] ?? 0}개</Text>
      </View>

      {dayItems.length === 0 ? (
        <>
          <Card style={styles.emptyCard}>
            <View style={styles.emptyIcon}><Icon name="event-busy" size={40} /></View>
            <Text style={styles.emptyTitle}>등록된 병원 일정이 없어요</Text>
            <Text style={styles.empty}>이 날은 예정된 병원 진료나 검사가 없어요</Text>
          </Card>
          <Button label="병원 안내문 찍어 추가" icon="document-scanner" size="large" onPress={() => router.push('/upload')} />
          <Button label="새 일정 직접 등록하기" icon="add-circle-outline" size="large" variant="secondary"
            onPress={() => router.push({ pathname: '/add', params: { date: selected } })} />
        </>
      ) : (
        <>
          {dayItems.map((item) => (
            <ScheduleRow key={item.key} item={item} showDate={false} onPress={() => openSchedule(item)} />
          ))}
          <Button
            label="이 날 일정 추가"
            icon="add-circle-outline"
            variant="secondary"
            size="large"
            onPress={() => setChoosing(true)}
            hint="안내문 찍기와 직접 입력 중에서 고를 수 있어요"
          />
        </>
      )}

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
  head: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs, paddingHorizontal: 4, marginTop: spacing.xs },
  headTitle: { flex: 1, fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
  headCount: { fontSize: typo.small.fontSize, fontWeight: '700', color: colors.textSub },
  emptyCard: { alignItems: 'center', gap: spacing.sm, paddingVertical: spacing.lg },
  emptyIcon: { width: 80, height: 80, borderRadius: radius.card + 4, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' },
  emptyTitle: { textAlign: 'center', fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
  empty: { textAlign: 'center', fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
});
