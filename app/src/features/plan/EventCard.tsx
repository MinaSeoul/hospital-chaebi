import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Badge } from '../../components/Badge';
import { Card } from '../../components/Card';
import { colors, fontSize, lineHeight, radius, spacing } from '../../theme';
import { useChecklist } from '../checklist/checklistStore';
import type { EventView } from './viewModel';

/**
 * 일정표의 일정 카드. 눌러서 상세 안내로 이동한다.
 *
 * 구성: 종류·연도 → 날짜와 시간(가장 크게) → 검사명 → 진료과·장소 → 준비사항 진행
 * 확인 필요 표시는 카드 오른쪽 위에 작은 배지 하나만 둔다.
 */
export function EventCard({
  planId,
  event,
  onPress,
}: {
  planId: string;
  event: EventView;
  onPress: () => void;
}) {
  const { isDone } = useChecklist(planId);
  const total = event.instructions.length;
  const done = event.instructions.filter((i) => isDone(i.id)).length;

  const times = event.times.map((t) => t.text).filter((t): t is string => !!t);
  const headline = [event.dateText, ...times].filter(Boolean).join('  ');
  const incomplete = !event.dateText || times.length === 0;

  const place = event.details
    .map((d) => d.text)
    .filter((t): t is string => !!t)
    .join(' · ');

  const showTitle = event.title !== event.kindLabel;

  const a11y = [
    event.kindLabel,
    event.title,
    event.dateText ?? '날짜 확인 필요',
    times[0] ?? '시간 확인 필요',
    '자세히 보기',
  ].join(', ');

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={a11y}
      onPress={onPress}
      style={({ pressed }) => [styles.pressable, pressed && styles.pressed]}
    >
      <Card>
        <View style={styles.top}>
          <Text style={styles.kind}>
            {event.kindLabel}
            {event.yearText ? `  ·  ${event.yearText}` : ''}
          </Text>
          {event.reviewCount > 0 ? <Badge label={`확인 필요 ${event.reviewCount}`} tone="caution" /> : null}
        </View>

        <Text style={[styles.headline, incomplete && styles.incomplete]}>
          {headline || '날짜와 시간을 확인해 주세요'}
          {headline && incomplete ? '  (일부 확인 필요)' : ''}
        </Text>

        {showTitle ? <Text style={styles.title}>{event.title}</Text> : null}
        {place ? <Text style={styles.place}>{place}</Text> : null}

        {total > 0 ? (
          <View style={styles.footer}>
            <Text style={styles.progress}>
              {done === total ? '준비사항을 모두 확인했어요' : `준비사항 ${total}개 중 ${done}개 확인`}
            </Text>
            <Text style={styles.chevron}>›</Text>
          </View>
        ) : (
          <Text style={styles.chevronAlone}>자세히 보기 ›</Text>
        )}
      </Card>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  pressable: { borderRadius: radius.card },
  pressed: { opacity: 0.92 },
  top: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.xs,
  },
  kind: { fontSize: fontSize.caption, lineHeight: lineHeight.caption, fontWeight: '700', color: colors.primary },
  headline: {
    marginTop: spacing.xs,
    fontSize: fontSize.title,
    lineHeight: lineHeight.title,
    fontWeight: '700',
    color: colors.text,
  },
  incomplete: { color: colors.caution },
  title: {
    marginTop: 4,
    fontSize: fontSize.bodyLarge,
    lineHeight: lineHeight.bodyLarge,
    fontWeight: '600',
    color: colors.text,
  },
  place: {
    marginTop: 2,
    fontSize: fontSize.body,
    lineHeight: lineHeight.body,
    color: colors.textSub,
  },
  footer: {
    marginTop: spacing.md,
    paddingTop: spacing.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.border,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  progress: { flex: 1, fontSize: fontSize.caption, lineHeight: lineHeight.caption, color: colors.textSub },
  chevronAlone: { marginTop: spacing.sm, alignSelf: 'flex-end', fontSize: fontSize.body, fontWeight: '700', color: colors.primary },
  chevron: { fontSize: fontSize.title, lineHeight: lineHeight.title, color: colors.textSub },
});
