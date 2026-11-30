import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Badge, ReviewBadge } from '../../components/Badge';
import { Icon } from '../../components/Icon';
import { colors, radius, shadow, spacing, typo } from '../../theme';
import { ddayText } from '../plan/viewModel';
import type { ScheduleItem } from './useSchedules';

/**
 * 일정 한 줄 카드 (시안 UI-01 ‘그 다음 병원 일정’).
 * 위: ● 날짜·시간 (D-9) / 가운데: 일정 이름 / 아래: 병원·장소 / 오른쪽: ›
 * 각 줄은 한 줄로 보여 주고 넘치면 ‘…’로 줄인다(전체 내용은 화면 읽기 이름에 담는다).
 * showDate=false이면 날짜를 빼고 시간만 보여 준다(달력에서 날짜를 고른 뒤).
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
  const dday = ddayText(item.dateKey, new Date());
  const when = [showDate ? item.dateText ?? '날짜 확인 필요' : null, item.timeText ?? '시간 확인 필요'].filter(Boolean).join(' ');
  const sub = [item.hospital, item.place].filter(Boolean).join(' · ');
  const missing = !item.dateKey || !item.timeText;

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={[item.dateText ?? '날짜 확인 필요', item.timeText ?? '시간 확인 필요', item.title, sub, item.sourceLabel,
        item.reviewCount > 0 ? '확인 필요' : null].filter(Boolean).join(', ')}
      onPress={onPress}
      style={({ pressed }) => [styles.card, pressed && styles.pressed]}
    >
      <View style={styles.body}>
        <View style={styles.whenRow}>
          <View style={[styles.dot, missing && styles.dotMissing]} />
          <Text numberOfLines={1} style={[styles.when, missing && styles.missing]}>
            {when}
            {showDate && dday ? <Text style={styles.dday}>  ({dday})</Text> : null}
          </Text>
        </View>
        <Text numberOfLines={1} style={styles.title}>{item.title}</Text>
        {sub ? <Text numberOfLines={1} style={styles.sub}>{sub}</Text> : null}
        {item.reviewCount > 0 || item.kind === 'manual' ? (
          <View style={styles.badges}>
            {item.reviewCount > 0 ? <ReviewBadge count={item.reviewCount} /> : null}
            {item.kind === 'manual' ? <Badge label="직접 입력" tone="neutral" icon="edit-calendar" /> : null}
          </View>
        ) : null}
      </View>
      <Icon name="chevron-right" size={28} color={colors.textSub} />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
    paddingVertical: 18,
    paddingHorizontal: 20,
    borderRadius: radius.card,
    backgroundColor: colors.card,
    ...shadow.card,
  },
  pressed: { opacity: 0.9 },
  body: { flex: 1, minWidth: 0, gap: 4 },
  whenRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  dot: { width: 8, height: 8, borderRadius: 4, backgroundColor: colors.brand },
  dotMissing: { backgroundColor: colors.caution },
  when: { flexShrink: 1, fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.primary },
  dday: { fontWeight: '600', color: colors.textSub },
  missing: { color: colors.caution },
  title: { fontSize: typo.title.fontSize, lineHeight: typo.title.lineHeight, fontWeight: '700', color: colors.text },
  sub: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  badges: { flexDirection: 'row', gap: 6, marginTop: 4, overflow: 'hidden' },
});
