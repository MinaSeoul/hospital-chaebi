import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Badge } from '../../components/Badge';
import { colors, radius, shadow, typo } from '../../theme';
import { distanceText } from '../plan/viewModel';
import type { ScheduleItem } from './useSchedules';

/**
 * 일정 한 줄 카드. 왼쪽에 날짜, 가운데에 이름·시간·장소, 오른쪽에 ›.
 * 눌러서 일정 상세로 이동한다. showDate=false이면 날짜 칸을 숨긴다(캘린더에서 날짜를 고른 뒤).
 */
export function ScheduleRow({
  item,
  onPress,
  showDate = true,
}: {
  item: ScheduleItem;
  onPress: () => void;
  showDate?: boolean;
}) {
  const [, month, day] = item.dateKey ? item.dateKey.split('-').map(Number) : [0, 0, 0];
  const weekday = item.dateText?.match(/\((.)\)/)?.[1] ?? '';
  const distance = distanceText(item.dateKey, new Date());
  const sub = [item.timeText ?? '시간 확인 필요', item.place].filter(Boolean).join(' · ');

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={[item.dateText ?? '날짜 확인 필요', item.timeText ?? '시간 확인 필요', item.title, item.place, item.sourceLabel]
        .filter(Boolean)
        .join(', ')}
      onPress={onPress}
      style={({ pressed }) => [styles.card, pressed && styles.pressed]}
    >
      {showDate ? (
        <View style={styles.dateCol}>
          {item.dateKey ? (
            <>
              <Text style={styles.month}>{month}월</Text>
              <Text style={styles.day}>{day}</Text>
              <Text style={styles.weekday}>{weekday}요일</Text>
            </>
          ) : (
            <Text style={styles.noDate}>날짜{'\n'}확인 필요</Text>
          )}
        </View>
      ) : null}

      <View style={styles.body}>
        <View style={styles.titleRow}>
          <Text style={styles.title}>{item.title}</Text>
        </View>
        <Text style={[styles.sub, !item.timeText && styles.subMissing]}>{sub}</Text>
        <View style={styles.badges}>
          {distance ? <Badge label={distance} tone="primary" /> : null}
          {item.kind === 'manual' ? <Badge label="직접 입력" tone="success" /> : null}
          {item.reviewCount > 0 ? <Badge label={`확인 필요 ${item.reviewCount}`} tone="caution" /> : null}
        </View>
      </View>

      <Text style={styles.chevron}>›</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 14,
    padding: 16,
    borderRadius: radius.card,
    backgroundColor: colors.card,
    ...shadow.card,
  },
  pressed: { opacity: 0.9 },
  dateCol: { width: 64, alignItems: 'center', paddingVertical: 8, borderRadius: radius.button, backgroundColor: colors.primarySoft },
  month: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.primary },
  day: { fontSize: 28, lineHeight: 34, fontWeight: '700', color: colors.primary },
  weekday: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.primary },
  noDate: { textAlign: 'center', fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.caution },
  body: { flex: 1, gap: 4 },
  titleRow: { flexDirection: 'row', alignItems: 'center' },
  title: { flexShrink: 1, fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.text },
  sub: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  subMissing: { color: colors.caution },
  badges: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 2 },
  chevron: { fontSize: 30, color: colors.textSub },
});
