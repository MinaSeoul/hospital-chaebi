import { StyleSheet, View } from 'react-native';
import { AppText as Text } from '../components/AppText';

import { SectionHeader } from '../components/Blocks';
import { Card } from '../components/Card';
import { Icon } from '../components/Icon';
import { Screen } from '../components/Screen';
import { todayKey } from '../features/schedule/dateUtils';
import { openSchedule } from '../features/schedule/openSchedule';
import { ScheduleRow } from '../features/schedule/ScheduleRow';
import { useSchedules, type ScheduleItem } from '../features/schedule/useSchedules';
import { colors, spacing, typo } from '../theme';

/** 날짜 키("2026-11-26")에서 "2026년 11월" 묶음 이름을 만든다. */
function monthLabel(dateKey: string): string {
  const [year, month] = dateKey.split('-');
  return `${year}년 ${Number(month)}월`;
}

/** 지난 일정을 최근 순으로 월별로 묶는다. */
function groupPastByMonth(items: readonly ScheduleItem[], today: string): { label: string; items: ScheduleItem[] }[] {
  const past = items.filter((item): item is ScheduleItem & { dateKey: string } => !!item.dateKey && item.dateKey < today)
    .sort((a, b) => b.dateKey.localeCompare(a.dateKey));
  const groups: { label: string; items: ScheduleItem[] }[] = [];
  for (const item of past) {
    const label = monthLabel(item.dateKey);
    const last = groups[groups.length - 1];
    if (last && last.label === label) last.items.push(item);
    else groups.push({ label, items: [item] });
  }
  return groups;
}

/** 지난 일정: 홈에는 최근 3개만 보이므로, 이전 일정 전체를 월별로 묶어 한눈에 보여 준다. */
export default function PastSchedulesScreen() {
  const { displayItems, hydrated } = useSchedules();
  const groups = groupPastByMonth(displayItems, todayKey());
  const total = groups.reduce((sum, group) => sum + group.items.length, 0);

  return (
    <Screen>
      {groups.map(group => (
        <View key={group.label} style={styles.section}>
          <SectionHeader title={group.label} right={`${group.items.length}건`} />
          {group.items.map(item => (
            <ScheduleRow key={item.key} item={item} onPress={() => openSchedule(item)} />
          ))}
        </View>
      ))}
      {hydrated && total === 0 ? (
        <Card style={styles.empty}>
          <Icon name="event-available" size={44} />
          <Text style={styles.emptyTitle}>지난 일정이 없어요</Text>
        </Card>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  section: { gap: spacing.sm },
  empty: { gap: spacing.sm, alignItems: 'center', paddingVertical: spacing.xl },
  emptyTitle: { textAlign: 'center', fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
});
