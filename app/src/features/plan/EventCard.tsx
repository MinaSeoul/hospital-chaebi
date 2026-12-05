import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Badge, ReviewBadge } from '../../components/Badge';
import { IconRow } from '../../components/Blocks';
import { Icon } from '../../components/Icon';
import { colors, radius, shadow, spacing, typo } from '../../theme';
import { useChecklist } from '../checklist/checklistStore';
import { checkEntries, entryDone } from './partChecks';
import { useGuideGroups } from './useGuideLayout';
import { tidyText } from './tidyText';
import { splitTitle } from './titleParts';
import type { EventView } from './viewModel';
import { isChecklistTask } from './instructionAttention';
import { eventTimeLabel } from './eventDisplay';

/** 일정표 카드. 선택하면 상세 안내를 연다. */
export function EventCard({
  planId,
  event,
  onPress,
  hospital,
  order,
  onReview,
  inGroup = false,
}: {
  planId: string;
  event: EventView;
  onPress: () => void;
  hospital?: string | null;
  /** 같은 날 여러 일정이면 ‘N번째 순서’ */
  order?: number;
  onReview?: () => void;
  inGroup?: boolean;
}) {
  const { isDone } = useChecklist(planId, `d:${planId}:${event.id}`, event.instructions.filter(i => i.originalTargetKeys?.length === 1 && i.originalTargetKeys[0] === `d:${planId}:${event.id}`).map(i => i.id));
  const tasks = event.instructions.filter(i => isChecklistTask(i) && i.group !== 'know');
  // 상세 화면과 같은 묶음으로, 체크칸이 있는 준비물만 센다.
  const checks = checkEntries(useGuideGroups(tasks));
  const total = checks.length;
  const done = checks.filter((e) => entryDone(isDone, e)).length;

  const times = event.times.map((t) => t.text).filter((t): t is string => !!t);
  const headline = inGroup ? times[0] ?? eventTimeLabel(event)
    : [event.dateText ?? '날짜 확인 필요', times[0] ?? eventTimeLabel(event)].join(' ');
  const incomplete = (!inGroup && event.dateReview.needsReview) || event.times.some(time => time.review.needsReview);
  const place = event.details.find((d) => d.label === '장소')?.text ?? null;
  const others = event.details.filter((d) => d.label !== '장소' && d.text).map((d) => d.text).join(' · ');
  const important = event.instructions.find((i) => i.important);

  const a11y = [
    hospital, event.title, event.dateText ?? '날짜 확인 필요', times[0] ?? eventTimeLabel(event), place,
    event.reviewCount > 0 ? '내용 확인' : null, '자세히 보기',
  ].filter(Boolean).join(', ');

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={a11y}
      onPress={onPress}
      style={({ pressed }) => [styles.card, inGroup && styles.inGroup, pressed && styles.pressed]}
    >
      <View style={styles.top}>
        {order ? <Badge label={`${order}번째 순서`} tone="neutral" /> : <Text style={styles.hospital}>{hospital ?? event.kindLabel}</Text>}
        {event.reviewCount > 0 ? <ReviewBadge count={event.reviewCount} onPress={onReview} /> : null}
      </View>

      {inGroup && !headline ? null : (
        <Text style={[styles.headline, inGroup && styles.headlineGroup, incomplete && styles.incomplete]}>
          {headline || '날짜와 시간을 확인해 주세요'}
        </Text>
      )}
      {event.title !== event.kindLabel || !order ? (
        <View style={styles.titleBox}>
          <Text style={[styles.title, inGroup && styles.titleGroup]}>{splitTitle(event.title).main}</Text>
          {splitTitle(event.title).extra ? <Text style={styles.titleExtra}>{splitTitle(event.title).extra}</Text> : null}
        </View>
      ) : null}

      <View style={styles.rows}>
        {times.length > 1 ? event.times.slice(1).map((t, i) => (
          <IconRow key={i} icon="schedule" tone={t.review.needsReview ? 'caution' : 'default'}>{t.label} {t.text ?? '확인 필요'}</IconRow>
        )) : null}
        {place ? <IconRow icon="place">{place}</IconRow> : null}
        {others ? <IconRow icon="medical-services" tone="sub">{others}</IconRow> : null}
      </View>

      {important ? (
        <View style={styles.important}>
          <Icon name="no-meals" size={22} color={colors.caution} />
          <Text style={styles.importantText}>{tidyText(important.text)}</Text>
        </View>
      ) : null}

      <View style={styles.footer}>
        <View style={styles.footerText}>
          {total > 0 ? (
            <Text style={styles.progress}>
              {done === total ? '준비물을 모두 챙겼어요' : `준비물 ${total}개 중 ${done}개 챙김`}
            </Text>
          ) : null}
        </View>
        <Icon name="chevron-right" size={28} color={colors.textSub} />
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: { gap: 6, padding: 20, borderRadius: 20, backgroundColor: colors.card, ...shadow.card },
  inGroup: { borderRadius: 0, shadowOpacity: 0, elevation: 0, backgroundColor: 'transparent' },
  pressed: { opacity: 0.92 },
  top: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: spacing.xs },
  hospital: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.success },
  headline: { ...typo.title, fontWeight: '700', color: colors.text },
  incomplete: { color: colors.caution },
  title: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '600', color: colors.text },
  titleBox: { gap: 2 },
  titleExtra: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  titleGroup: { ...typo.title, fontWeight: '800' },
  headlineGroup: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.primary },
  rows: { gap: 4 },
  important: {
    flexDirection: 'row', alignItems: 'flex-start', gap: spacing.xs, marginTop: 4,
    padding: spacing.sm, borderRadius: radius.button, borderWidth: 1, borderColor: colors.cautionBorder, backgroundColor: colors.cautionBg,
  },
  importantText: { flex: 1, fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.caution },
  footer: {
    flexDirection: 'row', alignItems: 'center', gap: spacing.xs, marginTop: spacing.xs, paddingTop: spacing.sm,
    borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border,
  },
  footerText: { flex: 1, gap: 2 },
  progress: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
});
