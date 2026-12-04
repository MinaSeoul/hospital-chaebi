import { useState } from 'react';
import { Pressable, StyleSheet, useWindowDimensions, View } from 'react-native';
import { AppText as Text } from './AppText';

import { addMonths, daysInMonth, toDateKey, WEEKDAYS, weekdayOf } from '../features/schedule/dateUtils';
import { colors, radius, shadow, typo } from '../theme';
import { Icon } from './Icon';

const MIN_YEAR = 2000;
const MAX_YEAR = 2100;

/**
 * 한 달 달력 (시안 UI-07). 날짜를 누르면 선택되고, 일정이 있는 날은 칸이 민트색이 되며 ‘진료·검사’ 라벨이 붙는다.
 * 오늘은 골랐을 때도 ‘오늘’, 그 밖의 고른 날은 ‘선택’ 라벨로도 알려 준다(색에만 기대지 않는다).
 * 달 이동: "2026년 11월"과 같은 줄 오른쪽 끝의 ‹ 오늘 › 로, 왼쪽 "2026년 11월 ▾"을 누르면 그 자리에서 연도·달 고르기가 펼쳐진다.
 * 캘린더 탭(일정 보기)과 일정 직접 입력(날짜 고르기)에서 함께 쓴다.
 */
export function MonthCalendar({
  year,
  month,
  onChangeMonth,
  selectedKey,
  onSelect,
  counts = {},
  labels = {},
  today,
  onToday,
}: {
  year: number;
  month: number;
  onChangeMonth: (next: { year: number; month: number }) => void;
  selectedKey: string | null;
  onSelect: (key: string) => void;
  /** 날짜 키 → 그날 일정 수 */
  counts?: Readonly<Record<string, number>>;
  /** 날짜 키 → 칸 안에 보여 줄 일정 종류 (예: 진료, 검사) */
  labels?: Readonly<Record<string, string>>;
  today: string;
  /** ‘오늘’을 눌렀을 때. 없으면 이번 달로만 이동한다 */
  onToday?: () => void;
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
          style={({ pressed }) => [styles.headTitleButton, picking && styles.titleButtonOn, pressed && styles.pressed]}
        >
          <Text style={styles.title}>
            {year}년 {month}월
          </Text>
          <Icon name={picking ? 'expand-less' : 'expand-more'} size={20} />
        </Pressable>

        {/* 연·월 고르기가 펼쳐져 있는 동안에는 한 달씩 넘기는 화살표를 숨겨 헷갈리지 않게 한다. */}
        {picking ? null : (
          <View style={styles.arrows}>
            <RoundArrow glyph="‹" a11y="이전 달" onPress={() => onChangeMonth(addMonths(year, month, -1))} />
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="오늘로 이동"
              onPress={onToday ?? (() => onChangeMonth({ year: ty, month: tm }))}
              style={({ pressed }) => [styles.todayButton, pressed && styles.pressed]}
            >
              <Text style={styles.todayText}>오늘</Text>
            </Pressable>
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
              <Text key={w} style={[styles.weekday, i === 0 && styles.sunday, i === 6 && styles.saturday]}>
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
                const label = labels[key] ?? (count > 0 ? '일정' : isToday ? '오늘' : selected ? '선택' : null);
                return (
                  <Pressable
                    key={di}
                    accessibilityRole="button"
                    accessibilityState={{ selected }}
                    accessibilityLabel={`${month}월 ${day}일 ${WEEKDAYS[di]}요일${isToday ? ', 오늘' : ''}${count > 0 ? `, 일정 ${count}개` : ''}`}
                    onPress={() => onSelect(key)}
                    style={styles.cell}
                  >
                    <View style={[styles.day, isToday && styles.dayToday, count > 0 && styles.dayEvent, selected && styles.daySelected]}>
                      <Text style={[styles.dayText, di === 0 && styles.sunday, di === 6 && styles.saturday,
                        (count > 0 || isToday) && styles.dayTextStrong, selected && styles.dayTextSelected]}>{day}</Text>
                      {label ? <Text numberOfLines={1} style={[styles.dayLabel, selected && styles.dayTextSelected]}>{label}</Text> : null}
                    </View>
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
      hitSlop={{ left: 4, right: 4 }}
      style={({ pressed }) => [styles.arrow, pressed && styles.pressed]}
    >
      <Icon name={glyph === '‹' ? 'chevron-left' : 'chevron-right'} size={28} />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  box: { gap: 4, padding: 16, borderRadius: 20, backgroundColor: colors.card, ...shadow.card },
  header: { flexWrap: 'wrap', flexDirection: 'row', alignItems: 'center', gap: 4, paddingBottom: 6 },
  titleButton: { flexDirection: 'row', alignItems: 'center', gap: 8, minHeight: 48, paddingHorizontal: 12, borderRadius: radius.button },
  // 휴대폰 폭(카드 안쪽 약 310)에서도 ‘2026년 11월 ‹ 오늘 ›’이 한 줄에 들어가도록 줄인 머리글 버튼
  headTitleButton: { flexShrink: 1, flexDirection: 'row', alignItems: 'center', gap: 2, minHeight: 48, paddingHorizontal: 4, borderRadius: radius.button },
  titleButtonOn: { backgroundColor: colors.primarySoft },
  title: { fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
  caret: { fontSize: typo.small.fontSize, color: colors.primary },
  // ‹ 오늘 ›은 같은 줄 오른쪽 끝(아래 날짜 칸이 끝나는 선)에 붙인다
  arrows: { flexDirection: 'row', gap: 4, marginLeft: 'auto' },
  arrow: { width: 40, height: 48, borderRadius: radius.button, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' },
  todayButton: { height: 48, paddingHorizontal: 10, borderRadius: radius.button, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center' },
  todayText: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.primary },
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
  saturday: { color: colors.success },
  cell: { flex: 1, alignItems: 'center', minHeight: 60, paddingVertical: 3 },
  day: { width: '92%', maxWidth: 52, minHeight: 54, borderRadius: 14, alignItems: 'center', justifyContent: 'center' },
  dayToday: { backgroundColor: colors.surface, borderWidth: 1.5, borderColor: colors.border },
  dayEvent: { backgroundColor: colors.primarySoft },
  daySelected: { backgroundColor: colors.primary, borderColor: colors.primary },
  dayText: { fontSize: typo.body.fontSize, lineHeight: 24, fontWeight: '500', color: colors.text },
  dayTextStrong: { fontWeight: '700' },
  dayTextSelected: { color: colors.onPrimary, fontWeight: '700' },
  dayLabel: { fontSize: typo.small.fontSize, lineHeight: 20, fontWeight: '700', color: colors.primary },
});
