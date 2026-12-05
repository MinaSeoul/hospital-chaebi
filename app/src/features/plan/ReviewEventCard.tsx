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
 * 위에서 아래로: 검사·진료 이름 → 시간(크게) → 장소. 오른쪽 위의 ‘저장’ 칸으로 저장할 일정인지 고르고,
 * 맨 아래 줄에는 ‘내용 확인’(있을 때)과 ‘고치기’ 버튼을 둔다.
 * 같은 예약으로 보이는 기존 일정이 있으면 카드 안에서 합칠지 묻는다.
 */
export function ReviewEventCard({
  event,
  selected,
  onToggle,
  onEdit,
  onReview,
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
  // 날짜가 없는 일정은 저장할 수 없다. ‘고치기’에서 날짜를 정하면 저장할 수 있다.
  const needsDate = !event.dateKey;
  const timeText = times[0] ?? eventTimeLabel(event);
  const rows = [
    ...(place ? [<IconRow key="place" icon="place" tone="sub">{place}</IconRow>] : []),
  ];

  return (
    <Pressable
      disabled={!onOpen}
      accessibilityRole={onOpen ? 'button' : undefined}
      accessibilityHint={onOpen ? '누르면 일정 상세를 봐요' : undefined}
      onPress={onOpen}
      style={({ pressed }) => [styles.card, inGroup && styles.inGroup, !selected && !needsDate && styles.off, pressed && styles.pressed]}
    >
      {/* 내용은 카드 왼쪽 끝부터 전체 폭으로 쓰고, 저장 선택 버튼만 오른쪽 위 모서리에 둔다. */}
      <View style={styles.titleRow}>
        <View style={styles.titleCol}>
          <Text style={styles.title}>{splitTitle(event.title).main}</Text>
          {splitTitle(event.title).extra ? <Text style={styles.titleExtra}>{splitTitle(event.title).extra}</Text> : null}
          {inGroup ? (
            <Text style={[styles.time, event.times.some(time => time.review.needsReview) && styles.incomplete]}>{timeText}</Text>
          ) : (
            <Text style={[styles.headline, (event.dateReview.needsReview || event.times.some(time => time.review.needsReview)) && styles.incomplete]}>
              {headline || '날짜와 시간을 확인해 주세요'}
            </Text>
          )}
        </View>
        {/* 저장할지 고르는 칸. 체크 상자만 있으면 무슨 칸인지 알기 어려워 ‘저장’ / ‘저장 안 함’ 글자를 함께 보여 준다. */}
        {needsDate ? (
          <View accessible accessibilityLabel={`${event.title} 날짜를 정해야 저장할 수 있어요`} style={[styles.save, styles.saveBlocked]}>
            <Icon name="event-busy" size={20} color={colors.caution} />
            <Text style={[styles.saveText, styles.saveTextBlocked]}>날짜 필요</Text>
          </View>
        ) : (
          <Pressable
            accessibilityRole="checkbox"
            accessibilityState={{ checked: selected }}
            accessibilityLabel={`${event.title} ${selected ? '저장할 일정이에요' : '저장하지 않을 일정이에요'}`}
            accessibilityHint={selected ? '누르면 저장할 일정에서 빼요' : '누르면 저장할 일정에 넣어요'}
            onPress={onToggle}
            hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}
            style={({ pressed }) => [styles.save, selected ? styles.saveOn : styles.saveOff, pressed && styles.pressed]}
          >
            <Icon name={selected ? 'check-circle' : 'radio-button-unchecked'} size={20} color={selected ? colors.onPrimary : colors.textSub} />
            <Text style={[styles.saveText, selected ? styles.saveTextOn : styles.saveTextOff]}>{selected ? '저장' : '저장 안 함'}</Text>
          </Pressable>
        )}
      </View>
      {rows}
      <View style={styles.bottom}>
        {review ? <View style={styles.center}><ReviewBadge count={event.reviewCount} onPress={onReview} /></View> : <View />}
        <Pressable accessibilityRole="button" accessibilityLabel={`${event.title} 고치기`} onPress={onEdit}
          hitSlop={{ top: 12, bottom: 12, left: 12, right: 12 }}
          style={({ pressed }) => [styles.edit, pressed && styles.pressed]}>
          <Icon name="edit" size={20} color={colors.primary} />
          <Text style={styles.editText}>고치기</Text>
        </Pressable>
      </View>

      {/* 날짜가 비어 있는 일정도 기존 일정과 합칠 수 있다. 합치면 기존 일정의 날짜를 쓴다. */}
      {match && (selected || needsDate) ? (
        <View style={styles.merge}>
          <IconRow icon="info-outline" tone="primary" strong>이미 등록한 일정과 같아 보여요</IconRow>
          <View style={styles.compare}>
            <View style={styles.compareCol}>
              <Text style={styles.compareLabel}>새로 찾은 일정</Text>
              <Text style={styles.compareValue}>{[event.dateText ?? '날짜 확인 필요', times[0]].filter(Boolean).join('\n')}</Text>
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
          <Button label={mergeChoice === null ? (needsDate ? '다른 일정이에요 (날짜를 정해 주세요)' : '따로 저장할게요') : '다른 일정이에요'}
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
  titleCol: { flex: 1, gap: 2 },
  bottom: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: spacing.sm, marginTop: spacing.xs },
  center: { justifyContent: 'center' },
  edit: { flexDirection: 'row', alignItems: 'center', gap: 4, minHeight: 34 },
  editText: { fontSize: typo.small.fontSize, lineHeight: 21, fontWeight: '700', color: colors.primary },
  time: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.primary },
  save: { flexDirection: 'row', alignItems: 'center', gap: 4, height: 34, paddingLeft: 8, paddingRight: 12, borderRadius: radius.chip, borderWidth: 1.5 },
  saveOn: { backgroundColor: colors.primary, borderColor: colors.primary },
  saveOff: { backgroundColor: colors.card, borderColor: colors.textSub },
  saveText: { fontSize: typo.small.fontSize, lineHeight: 21, fontWeight: '700' },
  saveTextOn: { color: colors.onPrimary },
  saveTextOff: { color: colors.textSub },
  saveBlocked: { backgroundColor: colors.cautionBg, borderColor: colors.cautionBorder },
  saveTextBlocked: { color: colors.caution },
  headline: { ...typo.title, fontWeight: '700', color: colors.text },
  incomplete: { color: colors.caution },
  title: { ...typo.headline, fontWeight: '800', color: colors.text },
  titleExtra: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  merge: { gap: spacing.sm, marginTop: spacing.sm, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.surface },
  compare: { flexDirection: 'row', gap: spacing.xs },
  compareCol: { flex: 1, gap: 2, padding: spacing.sm, borderRadius: radius.button, backgroundColor: colors.card },
  compareMine: { borderWidth: 1.5, borderColor: colors.primary },
  compareLabel: { fontSize: typo.small.fontSize, fontWeight: '700', color: colors.textSub },
  compareValue: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.text },
  compareSub: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
});
