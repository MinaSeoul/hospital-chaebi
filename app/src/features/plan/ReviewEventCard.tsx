import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { ReviewBadge } from '../../components/Badge';
import { IconRow } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { Icon } from '../../components/Icon';
import { colors, radius, shadow, spacing, typo } from '../../theme';
import type { ScheduleItem } from '../schedule/useSchedules';
import type { EventView } from './viewModel';
import { eventTimeLabel } from './eventDisplay';

/**
 * 등록 전 확인의 일정 카드 (시안 ui_12_1, ui_12_2, ui_12_3).
 * 왼쪽 위 체크박스(선택됨 / 저장하지 않아요), 오른쪽 위 ‘고치기’, 날짜·시간을 가장 크게, 확인 필요 칩, 장소, 출처.
 * 같은 예약으로 보이는 기존 일정이 있으면 카드 안에서 합칠지 묻는다.
 */
export function ReviewEventCard({
  event,
  selected,
  onToggle,
  onEdit,
  onReview,
  sources,
  match,
  mergeChoice,
  onMerge,
}: {
  event: EventView;
  selected: boolean;
  onToggle: () => void;
  onEdit: () => void;
  onReview: () => void;
  sources: string[];
  match: ScheduleItem | null;
  /** 합치기 선택: 기존 일정 key = 합치기, null = 따로 저장, undefined = 아직 고르지 않음 */
  mergeChoice: string | null | undefined;
  onMerge: (targetKey: string | null) => void;
}) {
  const times = event.times.map((t) => t.text).filter((t): t is string => !!t);
  const headline = [event.dateText ?? '날짜 확인 필요', times[0] ?? eventTimeLabel(event)].join(' ');
  const place = event.details.find((d) => d.label === '장소')?.text ?? null;

  return (
    <View style={[styles.card, !selected && styles.off]}>
      <View style={styles.top}>
        <Pressable
          accessibilityRole="checkbox"
          accessibilityState={{ checked: selected }}
          accessibilityLabel={`${event.title} ${selected ? '저장할 일정에 선택됨' : '저장하지 않음'}`}
          accessibilityHint={selected ? '누르면 저장할 일정에서 빼요' : '누르면 저장할 일정에 넣어요'}
          onPress={onToggle}
          hitSlop={8}
          style={styles.check}
        >
          <View style={[styles.box, selected && styles.boxOn]}>
            {selected ? <Icon name="check" size={24} color={colors.onPrimary} /> : null}
          </View>
          <Text style={[styles.checkText, !selected && styles.checkTextOff]}>{selected ? '선택됨' : '저장하지 않아요'}</Text>
        </Pressable>
        <Pressable accessibilityRole="button" accessibilityLabel={`${event.title} 고치기`} onPress={onEdit} hitSlop={8} style={styles.edit}>
          <Text style={styles.editText}>고치기</Text>
          <Icon name="edit" size={20} color={colors.text} />
        </Pressable>
      </View>

      <Text style={[styles.headline, (!event.dateText || event.times.some(time => time.review.needsReview)) && styles.incomplete]}>
        {headline || '날짜와 시간을 확인해 주세요'}
      </Text>
      {event.reviewCount > 0 ? <ReviewBadge count={event.reviewCount} onPress={onReview} /> : null}
      <Text style={styles.title}>{event.title}</Text>
      {place ? <IconRow icon="place" tone="sub">{place}</IconRow> : null}
      {sources.length ? <View style={styles.sources}>
        {sources.map((s) => <IconRow key={s} icon="receipt-long" tone="sub">{s}</IconRow>)}
      </View> : null}

      {match && selected ? (
        <View style={styles.merge}>
          <IconRow icon="info-outline" tone="primary" strong>이미 등록한 일정과 같아 보여요</IconRow>
          <View style={styles.compare}>
            <View style={styles.compareCol}>
              <Text style={styles.compareLabel}>새로 찾은 일정</Text>
              <Text style={styles.compareValue}>{[event.dateText, times[0]].filter(Boolean).join('\n')}</Text>
              <Text style={styles.compareSub}>{event.title}</Text>
            </View>
            <View style={[styles.compareCol, styles.compareMine]}>
              <Text style={styles.compareLabel}>내 일정</Text>
              <Text style={styles.compareValue}>{[match.dateText, match.timeText].filter(Boolean).join('\n')}</Text>
              <Text style={styles.compareSub}>{match.title}</Text>
            </View>
          </View>
          <Button label={mergeChoice === match.key ? '같은 일정으로 합칠게요' : '같은 일정이에요 (합치기)'}
            icon={mergeChoice === match.key ? 'check-circle' : undefined}
            variant={mergeChoice === match.key ? 'primary' : 'secondary'} onPress={() => onMerge(match.key)} />
          <Button label={mergeChoice === null ? '따로 저장할게요' : '다른 일정이에요'}
            icon={mergeChoice === null ? 'check-circle' : undefined}
            variant={mergeChoice === null ? 'primary' : 'outline'} onPress={() => onMerge(null)} />
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { gap: 6, padding: 20, borderRadius: 20, backgroundColor: colors.card, ...shadow.card },
  off: { opacity: 0.6 },
  top: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: spacing.xs },
  check: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs, minHeight: 48 },
  box: { width: 36, height: 36, borderRadius: 10, borderWidth: 2, borderColor: colors.textSub, alignItems: 'center', justifyContent: 'center' },
  boxOn: { backgroundColor: colors.primary, borderColor: colors.primary },
  checkText: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.text },
  checkTextOff: { color: colors.textSub },
  edit: { flexDirection: 'row', alignItems: 'center', gap: 4, minHeight: 48, paddingHorizontal: 4 },
  editText: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.text },
  headline: { fontSize: 24, lineHeight: 34, fontWeight: '700', color: colors.text },
  incomplete: { color: colors.caution },
  title: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, color: colors.text },
  sources: { marginTop: spacing.xs, gap: 2 },
  merge: { gap: spacing.sm, marginTop: spacing.sm, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.surface },
  compare: { flexDirection: 'row', gap: spacing.xs },
  compareCol: { flex: 1, gap: 2, padding: spacing.sm, borderRadius: radius.button, backgroundColor: colors.card },
  compareMine: { borderWidth: 1.5, borderColor: colors.primary },
  compareLabel: { fontSize: typo.small.fontSize, fontWeight: '700', color: colors.textSub },
  compareValue: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.text },
  compareSub: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
});
