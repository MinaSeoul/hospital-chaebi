import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from './AppText';
import { Icon } from './Icon';
import { MonthCalendar } from './MonthCalendar';
import { FieldCard } from './TextField';
import { dateLabel, parseDateKey, todayKey } from '../features/schedule/dateUtils';
import { colors, radius, spacing, typo } from '../theme';

function addDays(key: string, days: number): string {
  const p = parseDateKey(key)!;
  const d = new Date(p.year, p.month - 1, p.day + days);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

/** 방문 날짜 카드 (시안 ui_08_1): 고른 날짜 → 오늘·내일 빠른 선택 → 달력 */
export function ScheduleDateField({
  value,
  onChange,
  info,
}: {
  value: string | null;
  onChange: (value: string) => void;
  /** 날짜 아래 안내 (예: 안내문에 날짜가 없어요) */
  info?: string | null;
}) {
  const today = todayKey();
  const initial = parseDateKey(value ?? today) ?? parseDateKey(today)!;
  const [month, setMonth] = useState({ year: initial.year, month: initial.month });
  const pick = (key: string) => {
    onChange(key);
    const p = parseDateKey(key);
    if (p) setMonth({ year: p.year, month: p.month });
  };
  const quick = [{ label: '오늘', key: today }, { label: '내일', key: addDays(today, 1) }];
  return (
    <FieldCard label="방문 날짜" icon="calendar-month" required>
      <View style={[styles.value, !value && styles.valueEmpty]} accessible accessibilityLiveRegion="polite"
        accessibilityLabel={value ? `고른 날짜 ${dateLabel(value)}` : '날짜를 선택해 주세요'}>
        <Text style={[styles.valueText, !value && styles.placeholder]}>{value ? dateLabel(value) : '날짜를 선택해 주세요'}</Text>
        <Icon name="event" size={24} color={value ? colors.primary : colors.textSub} />
      </View>
      <View style={styles.chips}>
        {quick.map((q) => (
          <Pressable key={q.label} accessibilityRole="button" accessibilityState={{ selected: value === q.key }}
            onPress={() => pick(q.key)} style={[styles.chip, value === q.key && styles.chipOn]}>
            <Text style={[styles.chipText, value === q.key && styles.chipTextOn]}>{q.label}</Text>
          </Pressable>
        ))}
      </View>
      {info ? (
        <View style={styles.info}>
          <Icon name="info-outline" size={20} color={colors.caution} />
          <Text style={styles.infoText}>{info}</Text>
        </View>
      ) : null}
      <MonthCalendar year={month.year} month={month.month} onChangeMonth={setMonth}
        selectedKey={value} onSelect={onChange} today={today} />
    </FieldCard>
  );
}

const styles = StyleSheet.create({
  value: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', minHeight: 56,
    paddingHorizontal: 16, borderRadius: radius.button, borderWidth: 1.5, borderColor: colors.primary, backgroundColor: colors.surface,
  },
  valueEmpty: { borderColor: '#71877D' },
  valueText: { fontSize: typo.heading.fontSize, fontWeight: '700', color: colors.primary },
  placeholder: { fontSize: typo.body.fontSize, fontWeight: '400', color: colors.textSub },
  chips: { flexDirection: 'row', gap: spacing.xs },
  chip: { flex: 1, minHeight: 48, borderRadius: radius.button, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' },
  chipOn: { backgroundColor: colors.primarySoft, borderWidth: 2, borderColor: colors.primary },
  chipText: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.text },
  chipTextOn: { color: colors.primary },
  info: { flexDirection: 'row', alignItems: 'flex-start', gap: 6, padding: spacing.sm, borderRadius: radius.button, backgroundColor: colors.cautionBg },
  infoText: { flex: 1, fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.caution },
});
