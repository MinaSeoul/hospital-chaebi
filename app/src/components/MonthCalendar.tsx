import { Pressable, StyleSheet, Text, View } from 'react-native';

import { addMonths, daysInMonth, toDateKey, WEEKDAYS, weekdayOf } from '../features/schedule/dateUtils';
import { colors, radius, typo } from '../theme';

/**
 * 한 달 달력. 날짜를 누르면 선택되고, 일정이 있는 날은 아래에 점이 찍힌다.
 * 캘린더 탭(일정 보기)과 일정 직접 입력(날짜 고르기)에서 함께 쓴다.
 */
export function MonthCalendar({
  year,
  month,
  onChangeMonth,
  selectedKey,
  onSelect,
  counts = {},
  today,
}: {
  year: number;
  month: number;
  onChangeMonth: (next: { year: number; month: number }) => void;
  selectedKey: string | null;
  onSelect: (key: string) => void;
  /** 날짜 키 → 그날 일정 수 */
  counts?: Readonly<Record<string, number>>;
  today: string;
}) {
  const first = weekdayOf(year, month, 1);
  const total = daysInMonth(year, month);
  const cells: (number | null)[] = [
    ...Array.from({ length: first }, () => null),
    ...Array.from({ length: total }, (_, i) => i + 1),
  ];
  while (cells.length % 7 !== 0) cells.push(null);
  const weeks: (number | null)[][] = [];
  for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7));

  return (
    <View style={styles.box}>
      <View style={styles.header}>
        <NavButton label="‹ 이전" a11y="이전 달" onPress={() => onChangeMonth(addMonths(year, month, -1))} />
        <Text accessibilityRole="header" style={styles.title}>
          {year}년 {month}월
        </Text>
        <NavButton label="다음 ›" a11y="다음 달" onPress={() => onChangeMonth(addMonths(year, month, 1))} />
      </View>

      <View style={styles.week}>
        {WEEKDAYS.map((w, i) => (
          <Text key={w} style={[styles.weekday, i === 0 && styles.sunday]}>
            {w}
          </Text>
        ))}
      </View>

      {weeks.map((week, wi) => (
        <View key={wi} style={styles.week}>
          {week.map((day, di) => {
            if (!day) return <View key={di} style={styles.cell} />;
            const key = toDateKey(year, month, day);
            const count = counts[key] ?? 0;
            const selected = key === selectedKey;
            const isToday = key === today;
            return (
              <Pressable
                key={di}
                accessibilityRole="button"
                accessibilityState={{ selected }}
                accessibilityLabel={`${month}월 ${day}일 ${WEEKDAYS[di]}요일${isToday ? ', 오늘' : ''}${count > 0 ? `, 일정 ${count}개` : ''}`}
                onPress={() => onSelect(key)}
                style={styles.cell}
              >
                <View style={[styles.day, isToday && styles.dayToday, selected && styles.daySelected]}>
                  <Text style={[styles.dayText, di === 0 && styles.sunday, selected && styles.dayTextSelected]}>{day}</Text>
                </View>
                <View style={[styles.dot, count > 0 ? (selected ? styles.dotOnSelected : styles.dotOn) : null]} />
              </Pressable>
            );
          })}
        </View>
      ))}
    </View>
  );
}

function NavButton({ label, a11y, onPress }: { label: string; a11y: string; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={a11y}
      onPress={onPress}
      style={({ pressed }) => [styles.nav, pressed && styles.pressed]}
    >
      <Text style={styles.navText}>{label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  box: { gap: 4, padding: 12, borderRadius: radius.card, backgroundColor: colors.card, borderWidth: 1.5, borderColor: colors.border },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingBottom: 6 },
  title: { fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '800', color: colors.text },
  nav: { minHeight: 48, minWidth: 72, paddingHorizontal: 12, borderRadius: radius.button, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center' },
  navText: { fontSize: typo.small.fontSize, fontWeight: '800', color: colors.primary },
  pressed: { opacity: 0.85 },
  week: { flexDirection: 'row' },
  weekday: { flex: 1, textAlign: 'center', paddingVertical: 4, fontSize: typo.small.fontSize, fontWeight: '700', color: colors.textSub },
  sunday: { color: colors.danger },
  cell: { flex: 1, alignItems: 'center', minHeight: 54, paddingTop: 2 },
  day: { width: 40, height: 40, borderRadius: 20, alignItems: 'center', justifyContent: 'center' },
  dayToday: { borderWidth: 2, borderColor: colors.primary },
  daySelected: { backgroundColor: colors.primary },
  dayText: { fontSize: typo.body.fontSize, fontWeight: '600', color: colors.text },
  dayTextSelected: { color: colors.onPrimary, fontWeight: '800' },
  dot: { width: 7, height: 7, borderRadius: 4, marginTop: 3 },
  dotOn: { backgroundColor: colors.primary },
  dotOnSelected: { backgroundColor: colors.primary },
});
