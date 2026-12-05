import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Badge } from '../../components/Badge';
import { SectionHeader } from '../../components/Blocks';
import { Icon } from '../../components/Icon';
import { Button } from '../../components/Button';
import { cardPadding, colors, radius, shadow, spacing, typo } from '../../theme';
import { ConditionLine } from './ConditionLine';
import { instructionPresentation } from './conditionText';
import { EmphasizedText } from './MustKeepBox';
import type { InstructionView } from './viewModel';
import type { PlainGuide } from '../../api/plainGuides';
import { SAME_AS_ORIGINAL } from '../../api/plainGuideCore';
import { tidyText } from './tidyText';
import { OriginalToggle, originalStyles, useOpenSet } from './OriginalToggle';
import { isChecklistTask } from './instructionAttention';
import { ReferenceInstructions } from './ReferenceInstructions';
import { InstructionContentReview } from './InstructionContentReview';
import { GuideCard } from './OtherGuides';

/** 준비 완료와 원문 내용 확인을 별도로 처리한다. */
export function Checklist({
  items,
  isDone,
  onToggle,
  title = '방문 전 준비 체크리스트',
  plain = null,
  grouped = false,
  onReview,
  sourcePlanId,
  referenceItems = [],
}: {
  items: InstructionView[];
  isDone: (id: string) => boolean;
  onToggle: (id: string) => void;
  title?: string | null;
  plain?: ReadonlyMap<string, PlainGuide> | null;
  grouped?: boolean;
  onReview?: () => void;
  sourcePlanId?: string;
  /** 안내문 전체에 해당하는 공통 안내. 일정 안내와 함께 ‘참고 안내’에 읽기만 하게 보여 준다. */
  referenceItems?: InstructionView[];
}) {
  const tasks = items.filter(isChecklistTask);
  // 묶어서 보여 줄 때는 ‘찾은 일정 확인’처럼 일정 전에 챙길 안내만 체크하고, 참고 안내는 읽기만 한다.
  const checkable = grouped ? tasks.filter((i) => i.group !== 'know') : tasks;
  const reference = grouped ? [...tasks.filter((i) => i.group === 'know'), ...referenceItems.filter(isChecklistTask)] : [];
  const done = checkable.filter((i) => isDone(i.id)).length;
  const original = useOpenSet();

  const renderItem = (item: InstructionView) => {
    const checked = isDone(item.id);
    const guide = plain?.get(item.id);
    const contentReview = item.contentReview?.needsReview ?? (item.review.needsReview && item.review.kind === 'content');
    const easy = contentReview ? null : guide?.plainText ?? null;
    const presentation = instructionPresentation(easy ?? item.text, item.condition);
    const shown = presentation.text;
    const open = original.isOpen(item.id);
    const confirm = grouped && item.group !== 'prepare';
    return (
      <View key={item.id} style={styles.item}>
        <Pressable
          accessibilityRole="checkbox"
          accessibilityState={{ checked }}
          accessibilityLabel={`${item.categoryLabel}${item.review.needsReview ? `, ${item.review.label ?? '내용 확인'}` : ''}, ${presentation.condition ? `해당하는 경우 ${presentation.condition}, ` : ''}${shown}`}
          accessibilityHint={checked ? '누르면 확인을 취소해요' : confirm ? '누르면 읽고 확인했다고 표시해요' : '누르면 챙겼다고 표시해요'}
          onPress={() => onToggle(item.id)}
          style={({ pressed }) => [styles.wrap, pressed && styles.pressed]}
        >
          <View style={styles.top}>
            <View style={[styles.box, checked && styles.boxOn]}>
              <Icon name="check" size={24} color={checked ? colors.primary : colors.border} />
            </View>
            <Text style={[styles.category, item.important && !grouped && styles.categoryImportant]}>{item.categoryLabel}</Text>
            {item.review.needsReview ? <Badge label={item.review.label ?? '내용 확인'} tone={item.review.kind === 'link' ? 'neutral' : 'caution'} /> : null}
            <Badge label={confirm ? (checked ? '확인함' : '확인 전') : checked ? '완료' : '준비 전'} tone={checked ? 'success' : 'neutral'} />
          </View>
          <View style={styles.divider} />
          {presentation.condition ? <ConditionLine condition={presentation.condition} /> : null}
          <Text style={[styles.text, checked && styles.textDone]}>
            {checked ? shown : <EmphasizedText text={shown} strongStyle={styles.keyword} />}
          </Text>
        </Pressable>
        {easy ? <OriginalToggle open={open} onPress={() => original.toggle(item.id)} /> : null}
        {easy && open ? <Text style={originalStyles.original}>{tidyText(item.text)}</Text> : null}
        {guide && !easy && guide.reason !== SAME_AS_ORIGINAL ? <Text style={originalStyles.kept}>원문 그대로예요</Text> : null}
        {item.review.needsReview && item.review.message ? <Text style={styles.review}>{item.review.message}</Text> : null}
        {sourcePlanId ? <InstructionContentReview planId={sourcePlanId} item={item} /> : null}
        {item.review.needsReview && onReview && (!sourcePlanId || item.linkReview?.needsReview)
          ? <Button label={item.review.kind === 'link' ? '일정 선택하기' : '안내 내용 확인하기'} variant="outline" onPress={onReview} /> : null}
      </View>
    );
  };

  return (
    <View style={styles.wrap}>
      <ReferenceInstructions items={[...items, ...referenceItems]} />
      {grouped && checkable.length > 0 ? (
        <SectionHeader title="일정 전에 챙길 안내" right={<Badge label={`${done}/${checkable.length} 완료`} tone="success" />}
          sub="챙겼거나 읽고 확인했으면 눌러 주세요" />
      ) : title && checkable.length > 0 ? (
        <SectionHeader title={title} right={<Badge label={`${done}/${checkable.length} 완료`} tone="success" />}
          sub="터치해서 챙긴 항목을 체크해 보세요" />
      ) : null}
      {checkable.map(renderItem)}
      {reference.length ? <GuideCard title="참고 안내" sub="알아 두면 좋은 안내예요. 따로 확인하지 않아도 돼요" items={reference} planId={sourcePlanId} /> : null}
    </View>
  );
}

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
  text: { ...typo.body, fontWeight: '600', color: colors.text },
  keyword: { fontWeight: '800', color: colors.caution },
  textDone: { color: colors.textSub },
  review: { ...typo.body, color: colors.textSub },
});
