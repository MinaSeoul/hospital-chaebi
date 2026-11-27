import { useState } from 'react';
import { Pressable, StyleSheet, useWindowDimensions, View } from 'react-native';
import { AppText as Text } from './AppText';

import { addMonths, daysInMonth, toDateKey, WEEKDAYS, weekdayOf } from '../features/schedule/dateUtils';
import { colors, radius, typo } from '../theme';

const MIN_YEAR = 2000;
const MAX_YEAR = 2100;

/**
 * 한 달 달력. 날짜를 누르면 선택되고, 일정이 있는 날은 아래에 점이 찍힌다.
 * 달 이동: 오른쪽 위 ‹ › 로 한 달씩, 왼쪽 "2026년 11월 ▾"을 누르면 그 자리에서 연도·달 고르기가 펼쳐진다.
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
  const { width, fontScale } = useWindowDimensions();
  const [listMode, setListMode] = useState(false);
  const compact = width < 420 || fontScale > 1.3;
  const [picking, setPicking] = useState(false);
  const [pickYear, setPickYear] = useState(year);
  const [ty, tm] = today.split('-').map(Number);

  const first = weekdayOf(year, month, 1);
  const total = daysInMonth(year, month);
  const cells: (number | null)[] = [
    ...Array.from({ length: first }, () => null),
    ...Array.from({ length: total }, (_, i) => i + 1),
  ];
  while (cells.length % 7 !== 0) cells.push(null);
  const weeks: (number | null)[][] = [];
  for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7));

  const togglePicker = () => {
    setPickYear(year);
    setPicking((v) => !v);
  };

  return (
    <View style={styles.box}>
      <View style={styles.header}>
        <Pressable
          accessibilityRole="button"
          accessibilityState={{ expanded: picking }}
          accessibilityLabel={`${year}년 ${month}월. 눌러서 연도와 달을 바로 고르기`}
          onPress={togglePicker}
          style={({ pressed }) => [styles.titleButton, picking && styles.titleButtonOn, pressed && styles.pressed]}
        >
          <Text style={styles.title}>
            {year}년 {month}월
          </Text>
          <Text style={styles.caret}>{picking ? '▴' : '▾'}</Text>
        </Pressable>

        {/* 연·월 고르기가 펼쳐져 있는 동안에는 한 달씩 넘기는 화살표를 숨겨 헷갈리지 않게 한다. */}
        {picking ? null : (
          <View style={styles.arrows}>
            <RoundArrow glyph="‹" a11y="이전 달" onPress={() => onChangeMonth(addMonths(year, month, -1))} />
            <RoundArrow glyph="›" a11y="다음 달" onPress={() => onChangeMonth(addMonths(year, month, 1))} />
          </View>
        )}
      </View>

      {compact && !picking && <Pressable accessibilityRole="button" accessibilityState={{ expanded: listMode }}
        onPress={() => setListMode(!listMode)} style={styles.titleButton}>
        <Text style={styles.monthText}>{listMode ? '월 달력으로 보기' : '큰 날짜 목록에서 고르기'}</Text>
      </Pressable>}
      {compact && listMode && !picking ? Array.from({ length: total }, (_, i) => {
        const key = toDateKey(year, month, i + 1);
        const selected = key === selectedKey;
        return <Pressable key={key} accessibilityRole="button" accessibilityState={{ selected }}
          onPress={() => onSelect(key)} style={[styles.titleButton, selected && styles.titleButtonOn]}>
          <Text style={styles.monthText}>{selected ? '✓ ' : ''}{month}월 {i + 1}일 {WEEKDAYS[weekdayOf(year, month, i + 1)]}요일{counts[key] ? ` · 일정 ${counts[key]}건` : ''}</Text>
        </Pressable>;
      }) : picking ? (
        <View style={styles.panel}>
          <View style={styles.yearRow}>
            <RoundArrow glyph="‹" a11y="이전 해" onPress={() => setPickYear((y) => Math.max(MIN_YEAR, y - 1))} />
            <Text accessibilityRole="header" style={styles.yearText}>
              {pickYear}년
            </Text>
            <RoundArrow glyph="›" a11y="다음 해" onPress={() => setPickYear((y) => Math.min(MAX_YEAR, y + 1))} />
          </View>

          <View style={styles.monthGrid}>
            {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => {
              const selected = pickYear === year && m === month;
              const current = pickYear === ty && m === tm;
              return (
                <Pressable
                  key={m}
                  accessibilityRole="button"
                  accessibilityState={{ selected }}
                  accessibilityLabel={`${pickYear}년 ${m}월${current ? ', 이번 달' : ''}`}
                  onPress={() => {
                    setPicking(false);
                    onChangeMonth({ year: pickYear, month: m });
                  }}
                  style={({ pressed }) => [
                    styles.monthCell,
                    current && styles.monthCurrent,
                    selected && styles.monthSelected,
                    pressed && styles.pressed,
                  ]}
                >
                  <Text style={[styles.monthText, selected && styles.monthTextSelected]}>{m}월</Text>
                </Pressable>
              );
            })}
          </View>
        </View>
      ) : (
        <>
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
                    <View style={[styles.dot, count > 0 && styles.dotOn]} />
                  </Pressable>
                );
              })}
            </View>
          ))}
        </>
      )}
    </View>
  );
}

/** 동그란 ‹ › 버튼. 글자 대신 화살표만 쓰지만 화면 읽기 프로그램에는 이름을 읽어 준다. */
function RoundArrow({ glyph, a11y, onPress }: { glyph: string; a11y: string; onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={a11y}
      onPress={onPress}
      style={({ pressed }) => [styles.arrow, pressed && styles.pressed]}
    >
      <Text style={styles.arrowText}>{glyph}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  box: { gap: 4, padding: 14, borderRadius: radius.card, backgroundColor: colors.card, borderWidth: 1.5, borderColor: colors.border },
  header: { flexWrap: 'wrap', flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8, paddingBottom: 6 },
  titleButton: { flexDirection: 'row', alignItems: 'center', gap: 8, minHeight: 48, paddingHorizontal: 12, borderRadius: radius.button },
  titleButtonOn: { backgroundColor: colors.primarySoft },
  title: { fontSize: typo.title.fontSize + 2, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
  caret: { fontSize: 16, color: colors.primary },
  arrows: { flexDirection: 'row', gap: 8 },
  arrow: { width: 48, height: 48, borderRadius: 24, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center' },
  arrowText: { fontSize: 30, lineHeight: 34, fontWeight: '700', color: colors.primary },
  pressed: { opacity: 0.8 },

  panel: { gap: 14, paddingTop: 4, paddingBottom: 4 },
  yearRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  yearText: { fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.primary },
  monthGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  monthCell: { flexBasis: '22%', flexGrow: 1, minHeight: 52, borderRadius: radius.button, backgroundColor: colors.background, alignItems: 'center', justifyContent: 'center' },
  monthCurrent: { borderWidth: 2, borderColor: colors.primary },
  monthSelected: { backgroundColor: colors.primary, borderColor: colors.primary },
  monthText: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.text },
  monthTextSelected: { color: colors.onPrimary },

  week: { flexDirection: 'row' },
  weekday: { flex: 1, textAlign: 'center', paddingVertical: 4, fontSize: typo.small.fontSize, fontWeight: '700', color: colors.textSub },
  sunday: { color: colors.danger },
  cell: { flex: 1, alignItems: 'center', minHeight: 54, paddingTop: 2 },
  day: { width: 40, height: 40, borderRadius: 20, alignItems: 'center', justifyContent: 'center' },
  dayToday: { borderWidth: 2, borderColor: colors.primary },
  daySelected: { backgroundColor: colors.primary },
  dayText: { fontSize: typo.body.fontSize, fontWeight: '600', color: colors.text },
  dayTextSelected: { color: colors.onPrimary, fontWeight: '700' },
  dot: { width: 7, height: 7, borderRadius: 4, marginTop: 3 },
  dotOn: { backgroundColor: colors.primary },
});
