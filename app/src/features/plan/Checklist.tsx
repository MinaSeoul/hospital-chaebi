import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Badge } from '../../components/Badge';
import { SectionHeader } from '../../components/Blocks';
import { Icon } from '../../components/Icon';
import { Button } from '../../components/Button';
import { cardPadding, colors, radius, shadow, spacing, typo } from '../../theme';
import { ConditionLine, WhenLine } from './ConditionLine';
import { instructionPresentation, leadingWhen } from './conditionText';
import { EmphasizedText } from './MustKeepBox';
import type { InstructionView } from './viewModel';
import type { PlainGuide } from '../../api/plainGuides';
import { SAME_AS_ORIGINAL } from '../../api/plainGuideCore';
import { splitSentences, stripLeadingNumber, tidyText } from './tidyText';
import { OriginalToggle, originalStyles, useOpenSet } from './OriginalToggle';
import { isChecklistTask } from './instructionAttention';
import { ReferenceInstructions } from './ReferenceInstructions';
import { InstructionContentReview } from './InstructionContentReview';
import { GuideCard } from './OtherGuides';
import { CategoryLabel, EmojiMark } from './CategoryLabel';
import { useGuideGroups } from './useGuideLayout';
import type { GuideEntry } from './guideGroups';

/**
 * 카드 본문을 읽기 쉽게 나눈다. 글자는 바꾸지 않고 자리만 옮긴다.
 * 맨 앞 목록 번호는 떼고, 앞머리의 때·날짜는 카드 머리로 올리고, 문장마다 줄을 나눈다.
 */
function cardBody(text: string): { when: string | null; body: string } {
  const plain = stripLeadingNumber(text);
  const head = leadingWhen(plain);
  return { when: head?.when ?? null, body: splitSentences(head ? head.rest : plain).join('\n') };
}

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

  const groups = useGuideGroups(checkable);

  // 상자 안의 세부 안내 한 줄. 세부 안내마다 체크칸과 내용에 맞는 이모지를 둔다.
  const renderItem = ({ item, mark, keywords: aiKeywords }: GuideEntry, groupTitle: string, first: boolean) => {
    const checked = isDone(item.id);
    const guide = plain?.get(item.id);
    const contentReview = item.contentReview?.needsReview ?? (item.review.needsReview && item.review.kind === 'content');
    const easy = contentReview ? null : guide?.plainText ?? null;
    const presentation = instructionPresentation(easy ?? item.text, item.condition);
    const shown = presentation.text;
    const card = cardBody(shown);
    // AI가 고른 키워드가 보여 주는 문장에 있으면 그것만 칠하고, 없으면(쉬운 말 등) 기존 강조 규칙을 쓴다.
    const squash = (t: string) => t.replace(/\s+/g, ' ');
    const keywords = aiKeywords && aiKeywords.some((k) => squash(shown).includes(squash(k).trim())) ? aiKeywords : null;
    const open = original.isOpen(item.id);
    const confirm = grouped && item.group !== 'prepare';
    const badges = item.review.needsReview || checked;
    return (
      <View key={item.id} style={[styles.entry, !first && styles.entryLine]}>
        <Pressable
          accessibilityRole="checkbox"
          accessibilityState={{ checked }}
          accessibilityLabel={`${groupTitle}${item.review.needsReview ? `, ${item.review.label ?? '내용 확인'}` : ''}, ${presentation.condition ? `해당하는 경우 ${presentation.condition}, ` : ''}${shown}`}
          accessibilityHint={checked ? '누르면 확인을 취소해요' : confirm ? '누르면 읽고 확인했다고 표시해요' : '누르면 챙겼다고 표시해요'}
          onPress={() => onToggle(item.id)}
          style={({ pressed }) => [styles.row, pressed && styles.pressed]}
        >
          <View style={[styles.box, checked && styles.boxOn]}>
            <Icon name="check" size={24} color={checked ? colors.primary : colors.border} />
          </View>
          {mark ? <EmojiMark mark={mark} size={22} /> : null}
          <View style={styles.content}>
            {badges ? (
              <View style={styles.badges}>
                {item.review.needsReview ? <Badge label={item.review.label ?? '내용 확인'} tone={item.review.kind === 'link' ? 'neutral' : 'caution'} /> : null}
                {/* 체크 전 상태는 빈 체크칸이 이미 보여 주므로, 배지는 확인·완료한 뒤에만 둔다. */}
                {checked ? <Badge label={confirm ? '확인함' : '완료'} tone="success" /> : null}
              </View>
            ) : null}
            {card.when ? <WhenLine>{checked ? card.when : <EmphasizedText text={card.when} strongStyle={styles.keyword} keywords={keywords} />}</WhenLine> : null}
            {presentation.condition ? <ConditionLine condition={presentation.condition} /> : null}
            <Text style={[styles.text, checked && styles.textDone]}>
              {checked ? card.body : <EmphasizedText text={card.body} strongStyle={styles.keyword} keywords={keywords} />}
            </Text>
          </View>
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
      {/* 같은 묶음(예: 접수·도착)의 안내는 제목 하나 아래 한 상자로 모은다. 묶음은 서버 AI가 정하고, 못 받으면 종류별로 묶는다. */}
      {groups.map((group) => (
        <View key={group.key} style={styles.item}>
          <CategoryLabel mark={group} label={group.title}
            style={[styles.category, !grouped && group.items.some(({ item }) => item.important) && styles.categoryImportant]} />
          <View style={styles.divider} />
          {group.items.map((entry, index) => renderItem(entry, group.title, index === 0))}
        </View>
      ))}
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
  box: { width: 36, height: 36, borderRadius: 10, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' },
  boxOn: { backgroundColor: colors.successBg },
  entry: { gap: spacing.sm },
  entryLine: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border, paddingTop: spacing.sm },
  row: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.xs },
  content: { flex: 1, gap: spacing.xs },
  badges: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
  category: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.primary },
  categoryImportant: { color: colors.caution },
  text: { ...typo.body, fontWeight: '600', color: colors.text },
  keyword: { fontWeight: '800', color: colors.caution },
  textDone: { color: colors.textSub },
  review: { ...typo.body, color: colors.textSub },
});
