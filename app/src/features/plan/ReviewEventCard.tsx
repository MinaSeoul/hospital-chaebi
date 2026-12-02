import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { ReviewBadge } from '../../components/Badge';
import { IconRow } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { Icon } from '../../components/Icon';
import { colors, radius, shadow, spacing, typo } from '../../theme';
import type { ScheduleItem } from '../schedule/useSchedules';
import { splitTitle } from './titleParts';
import type { EventView } from './viewModel';
import { eventTimeLabel } from './eventDisplay';

/**
 * 등록 전 확인의 일정 카드 (시안 ui_12_1, ui_12_2, ui_12_3).
 * 맨 위에 일정 이름과 오른쪽 체크박스, ‘고치기’는 맨 아래 줄 오른쪽(확인 필요가 있으면 그 칩과 같은 줄, 없으면 마지막 정보 줄 옆), 날짜·시간을 가장 크게, 장소, 출처.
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
  inGroup = false,
  onOpen,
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
  inGroup?: boolean;
  onOpen?: () => void;
}) {
  const times = event.times.map((t) => t.text).filter((t): t is string => !!t);
  const headline = [event.dateText ?? '날짜 확인 필요', times[0] ?? eventTimeLabel(event)].join(' ');
  const place = event.details.find((d) => d.label === '장소')?.text ?? null;

  const review = event.reviewCount > 0;
  const editButton = (
    <Pressable accessibilityRole="button" accessibilityLabel={`${event.title} 고치기`} onPress={onEdit} hitSlop={{ top: 12, bottom: 12, left: 12, right: 12 }} style={styles.edit}>
      <Text style={styles.editText}>고치기</Text>
      <Icon name="edit" size={20} color={colors.text} />
    </Pressable>
  );

  return (
    <Pressable
      disabled={!onOpen}
      accessibilityRole={onOpen ? 'button' : undefined}
      accessibilityHint={onOpen ? '누르면 일정 상세를 봐요' : undefined}
      onPress={onOpen}
      style={({ pressed }) => [styles.card, inGroup && styles.inGroup, !selected && styles.off, pressed && styles.pressed]}
    >
      <View style={[styles.titleRow, splitTitle(event.title).extra ? styles.titleRowSpaced : null]}>
        <View style={styles.titleCol}>
          {inGroup ? null : (
            <Text style={[styles.headline, (event.dateReview.needsReview || event.times.some(time => time.review.needsReview)) && styles.incomplete]}>
              {headline || '날짜와 시간을 확인해 주세요'}
            </Text>
          )}
          <Text style={[styles.title, inGroup && styles.titleGroup]}>{splitTitle(event.title).main}</Text>
          {splitTitle(event.title).extra ? <Text style={styles.titleExtra}>{splitTitle(event.title).extra}</Text> : null}
        </View>
        <Pressable
          accessibilityRole="checkbox"
          accessibilityState={{ checked: selected }}
          accessibilityLabel={`${event.title} ${selected ? '저장할 일정이에요' : '저장하지 않을 일정이에요'}`}
          accessibilityHint={selected ? '누르면 저장할 일정에서 빼요' : '누르면 저장할 일정에 넣어요'}
          onPress={onToggle}
          hitSlop={8}
          style={styles.check}
        >
          <View style={[styles.box, selected && styles.boxOn]}>
            {selected ? <Icon name="check" size={24} color={colors.onPrimary} /> : null}
          </View>
        </Pressable>
      </View>
      {(() => {
        const rows = [
          ...(inGroup ? [<IconRow key="time" icon="schedule" tone={event.times.some(time => time.review.needsReview) ? 'caution' : 'sub'}>{times[0] ?? eventTimeLabel(event)}</IconRow>] : []),
          ...(place ? [<IconRow key="place" icon="place" tone="sub">{place}</IconRow>] : []),
          ...sources.map((src) => <IconRow key={src} icon="receipt-long" tone="sub">{src}</IconRow>),
        ];
        if (review || !rows.length) {
          return <>
            {rows}
            <View style={[styles.bottom, review && rows.length ? styles.bottomSpaced : null]}>
              {review ? <View style={styles.center}><ReviewBadge count={event.reviewCount} onPress={onReview} /></View> : <View />}
              {editButton}
            </View>
          </>;
        }
        return <>
          {rows.slice(0, -1)}
          <View style={styles.bottom}>
            <View style={styles.lastRow}>{rows[rows.length - 1]}</View>
            {editButton}
          </View>
        </>;
      })()}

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
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: { gap: 6, padding: 20, borderRadius: 20, backgroundColor: colors.card, ...shadow.card },
  inGroup: { borderRadius: 0, shadowOpacity: 0, elevation: 0, backgroundColor: 'transparent', paddingTop: 20, paddingBottom: 20 },
  off: { opacity: 0.6 },
  pressed: { opacity: 0.85 },
  titleRow: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.sm },
  titleRowSpaced: { marginBottom: spacing.xs },
  titleCol: { flex: 1, gap: 2 },
  lastRow: { flex: 1 },
  bottomSpaced: { marginTop: spacing.xs },
  bottom: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: spacing.sm },
  center: { justifyContent: 'center' },
  check: { minHeight: 48, justifyContent: 'flex-start' },
  box: { width: 36, height: 36, borderRadius: 10, borderWidth: 2, borderColor: colors.textSub, alignItems: 'center', justifyContent: 'center' },
  boxOn: { backgroundColor: colors.primary, borderColor: colors.primary },
  edit: { flexDirection: 'row', alignItems: 'center', gap: 4, height: typo.body.lineHeight, paddingHorizontal: 4 },
  editText: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.text },
  headline: { fontSize: 24, lineHeight: 34, fontWeight: '700', color: colors.text },
  incomplete: { color: colors.caution },
  title: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, color: colors.text },
  titleExtra: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  titleGroup: { fontSize: 22, lineHeight: 31, fontWeight: '800' },
  merge: { gap: spacing.sm, marginTop: spacing.sm, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.surface },
  compare: { flexDirection: 'row', gap: spacing.xs },
  compareCol: { flex: 1, gap: 2, padding: spacing.sm, borderRadius: radius.button, backgroundColor: colors.card },
  compareMine: { borderWidth: 1.5, borderColor: colors.primary },
  compareLabel: { fontSize: typo.small.fontSize, fontWeight: '700', color: colors.textSub },
  compareValue: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.text },
  compareSub: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
});
