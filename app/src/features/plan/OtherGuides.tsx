import { StyleSheet, View } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { Badge } from '../../components/Badge';
import { SectionHeader } from '../../components/Blocks';
import { cardPadding, colors, radius, spacing, typo } from '../../theme';
import { ConditionLine } from './ConditionLine';
import { CategoryLabel, EmojiMark } from './CategoryLabel';
import { useGuideGroups } from './useGuideLayout';
import { instructionPresentation } from './conditionText';
import { InstructionContentReview } from './InstructionContentReview';
import type { InstructionView } from './viewModel';

/**
 * 일정 저장 전에 보여 주는 ‘그 밖의 안내’. 체크나 확인 없이 읽기만 한다. 항목별 체크는 저장한 뒤 일정 화면에서 한다.
 * 일정이 다가왔을 때 챙겨야 하는 안내(금식·복약·주의사항은 ‘꼭 지켜’, 준비물·도착은 ‘준비’)와
 * 알아 두면 되는 참고 안내(수납·운영시간·생활 안내 등)를 두 덩어리로 나눈다. 분류는 viewModel의 group을 따른다.
 */
export function OtherGuides({ items }: { items: InstructionView[] }) {
  const before = items.filter(item => item.group !== 'know');
  const reference = items.filter(item => item.group === 'know');
  if (!before.length && !reference.length) return null;
  return (
    <>
      {before.length ? <GuideCard title="일정 전에 챙길 안내" sub="저장하면 일정 화면에서 체크할 수 있어요" items={before} emphasize /> : null}
      {reference.length ? <GuideCard title="참고 안내" sub="알아 두면 좋은 안내예요. 따로 확인하지 않아도 돼요" items={reference} /> : null}
    </>
  );
}

/** planId를 주면 내용 확인이 붙은 안내에 ‘내용 확인’ 칩과 ‘안내 내용 확인하기’ 버튼을 함께 보여 준다(저장한 일정 상세). */
export function GuideCard({ title, sub, items, emphasize = false, planId }: { title: string; sub: string; items: InstructionView[]; emphasize?: boolean; planId?: string }) {
  const groups = useGuideGroups(items);
  return (
    <View style={styles.wrap}>
      <SectionHeader title={title} right={`${items.length}가지`} sub={sub} />
      <View style={styles.card}>
        {groups.map((group, groupIndex) => (
          <View key={group.key} style={[styles.row, groupIndex > 0 && styles.line]}>
            <CategoryLabel mark={group} label={group.title}
              style={[styles.category, emphasize && group.items.some(({ item }) => item.important) && styles.important]} />
            {group.items.map(({ item, mark }) => {
              const presentation = instructionPresentation(item.text, item.condition);
              return (
                <View key={item.id} style={styles.entry}>
                  {mark ? <EmojiMark mark={mark} size={20} /> : null}
                  <View style={styles.entryBody}>
                    {planId && item.review.needsReview && item.review.kind === 'content' ? <Badge label={item.review.label ?? '내용 확인'} tone="caution" /> : null}
                    {presentation.condition ? <ConditionLine condition={presentation.condition} /> : null}
                    <Text style={styles.text}>{presentation.text}</Text>
                    {planId ? <InstructionContentReview planId={planId} item={item} /> : null}
                  </View>
                </View>
              );
            })}
          </View>
        ))}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.sm },
  card: { borderRadius: radius.card, backgroundColor: colors.card, overflow: 'hidden' },
  row: { gap: 4, padding: cardPadding },
  entry: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.xs, marginTop: spacing.xs },
  entryBody: { flex: 1, gap: 4 },
  line: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border },
  category: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.primary },
  important: { color: colors.caution },
  text: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.text },
});
