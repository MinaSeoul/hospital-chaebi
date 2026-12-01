import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Button } from '../../components/Button';
import { ReferenceInstructions } from './ReferenceInstructions';
import { isChecklistTask, needsInstructionAction } from './instructionAttention';
import { InstructionContentReview } from './InstructionContentReview';
import { Badge } from '../../components/Badge';
import { SectionHeader } from '../../components/Blocks';
import { Icon } from '../../components/Icon';
import { cardPadding, colors, radius, shadow, spacing, typo } from '../../theme';
import { ConditionLine } from './ConditionLine';
import { withoutLeadingCondition } from './conditionText';
import { EmphasizedText } from './MustKeepBox';
import type { InstructionGroup, InstructionView } from './viewModel';
import type { PlainGuide } from '../../api/plainGuides';
import { tidyText } from './tidyText';
import { OriginalToggle, originalStyles, useOpenSet } from './OriginalToggle';

/**
 * 방문 전 준비 체크리스트 (시안 ui_06_2). 항목마다 흰 카드.
 * 첫 줄: 네모 체크 · 분류(‘준비물’) · (‘확인 필요’ 칩) · ‘완료 / 준비 전’ 칩. 그 아래 본문은 카드 폭을 모두 쓴다.
 * 원문은 줄이거나 바꾸지 않고 그대로 보여 주며, 때와 금지·중단 표현만 딥로즈 굵은 글씨로 돋보이게 한다.
 */
export function Checklist({
  items,
  isDone,
  onToggle,
  title = '방문 전 준비 체크리스트',
  plain = null,
  grouped = false,
  onReview,
  sourcePlanId,
}: {
  items: InstructionView[];
  isDone: (id: string) => boolean;
  onToggle: (id: string) => void;
  title?: string | null;
  plain?: ReadonlyMap<string, PlainGuide> | null;
  grouped?: boolean;
  onReview?: () => void;
  sourcePlanId?: string;
}) {
  const tasks = items.filter(isChecklistTask);
  const done = tasks.filter((i) => isDone(i.id)).length;
  const original = useOpenSet();
  const sections = grouped
    ? GROUPS.map((g) => ({ ...g, items: tasks.filter((i) => i.group === g.key) })).filter((g) => g.items.length)
    : [];

  const renderItem = (item: InstructionView) => {
    const checked = isDone(item.id);
    const guide = plain?.get(item.id);
    const easy = guide?.plainText ?? null;
    const shown = withoutLeadingCondition(easy ?? tidyText(item.text), item.condition);
    const open = original.isOpen(item.id);
    const confirm = grouped && item.group !== 'prepare';
    return (
      <View key={item.id} style={styles.wrap}>
      <Pressable
        accessibilityRole="checkbox"
        accessibilityState={{ checked }}
        accessibilityLabel={`${item.categoryLabel}${item.review.needsReview ? `, ${item.review.label}` : ''}, ${item.condition ? `해당하는 경우 ${item.condition}, ` : ''}${shown}`}
        accessibilityHint={checked ? '누르면 확인을 취소해요' : confirm ? '누르면 읽고 확인했다고 표시해요' : '누르면 챙겼다고 표시해요'}
        onPress={() => onToggle(item.id)}
        style={({ pressed }) => [styles.item, pressed && styles.pressed]}
      >
        <View style={styles.top}>
          <View style={[styles.box, checked && styles.boxOn]}>
            <Icon name="check" size={24} color={checked ? colors.primary : colors.border} />
          </View>
          <Text style={[styles.category, item.important && !grouped && styles.categoryImportant]}>{item.categoryLabel}</Text>
          {item.review.needsReview ? <Badge label={item.review.label ?? "내용 확인"} tone={item.review.kind === "link" ? "primary" : "caution"} /> : null}
          <Badge label={confirm ? (checked ? '확인함' : '확인 전') : checked ? '완료' : '준비 전'} tone={checked ? 'success' : 'neutral'} />
        </View>
        <View style={styles.divider} />
        {item.condition ? <ConditionLine condition={item.condition} /> : null}
        <Text style={[styles.text, checked && styles.textDone]}>
          {/* 챙긴 항목은 강조를 거두고 회색으로 둔다 */}
          {checked ? shown : <EmphasizedText text={shown} strongStyle={styles.keyword} />}
        </Text>
        {easy ? <OriginalToggle open={open} onPress={() => original.toggle(item.id)} /> : null}
        {easy && open ? <Text style={originalStyles.original}>{tidyText(item.text)}</Text> : null}
        {guide && !easy ? <Text style={originalStyles.kept}>원문 그대로예요</Text> : null}
      </Pressable>
      {item.review.needsReview ? <Text style={styles.groupSub}>{item.review.message}</Text> : null}
      {sourcePlanId ? <InstructionContentReview planId={sourcePlanId} item={item} /> : null}
      </View>
    );
  };

  return (
    <View style={styles.wrap}>
      {title ? (
        <SectionHeader
          title={title}
          right={<Badge label={`${done}/${tasks.length} 완료`} tone="success" />}
          sub={grouped ? '확인했거나 챙긴 항목을 눌러 주세요' : '터치해서 챙긴 항목을 체크해 보세요'}
        />
      ) : null}
      {grouped
        ? sections.map((g, index) => (
            <View key={g.key} style={styles.wrap}>
              {index > 0 ? <View style={styles.sectionLine} /> : null}
              <View style={styles.group}>
                <Icon name={g.icon} size={26} color={colors.primary} />
                <Text accessibilityRole="header" style={styles.groupTitle}>{g.title} · {g.items.length}가지</Text>
              </View>
              <Text style={styles.groupSub}>{g.sub}</Text>
              {g.items.map(renderItem)}
            </View>
          ))
        : tasks.map(renderItem)}
      {onReview && tasks.some(needsInstructionAction) ? <Button label="확인이 필요한 준비사항 보기" variant="outline" onPress={onReview} /> : null}
      <ReferenceInstructions items={items} />
    </View>
  );
}

const GROUPS: { key: InstructionGroup; title: string; sub: string; icon: 'error-outline' | 'playlist-add-check' | 'info-outline' }[] = [
  { key: 'keep', title: '꼭 지켜 주세요', sub: '읽고 확인했으면 눌러 주세요', icon: 'error-outline' },
  { key: 'prepare', title: '준비해 주세요', sub: '챙겼으면 눌러 주세요', icon: 'playlist-add-check' },
  { key: 'know', title: '참고해 주세요', sub: '읽고 확인했으면 눌러 주세요', icon: 'info-outline' },
];

const styles = StyleSheet.create({
  wrap: { gap: spacing.sm },
  item: {
    gap: spacing.sm, minHeight: 72,
    padding: cardPadding, borderRadius: radius.card, backgroundColor: colors.card, ...shadow.card,
  },
  divider: { height: StyleSheet.hairlineWidth, backgroundColor: colors.border, marginVertical: 2 },
  pressed: { opacity: 0.85 },
  top: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  box: { width: 36, height: 36, borderRadius: 10, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' },
  boxOn: { backgroundColor: colors.successBg },
  category: { flex: 1, fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.primary },
  categoryImportant: { color: colors.caution },
  text: { fontSize: 19, lineHeight: 30, fontWeight: '600', color: colors.text },
  keyword: { fontWeight: '800', color: colors.caution },
  textDone: { color: colors.textSub },
  group: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs, marginTop: spacing.sm, paddingHorizontal: 4 },
  groupSub: { marginTop: -4, paddingHorizontal: 4, fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
  sectionLine: { height: 1, backgroundColor: colors.border, marginTop: spacing.lg },
  groupTitle: { flexShrink: 1, fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '800', color: colors.primary },
});
