import { StyleSheet, View } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { Badge } from '../../components/Badge';
import { SectionHeader } from '../../components/Blocks';
import { cardPadding, colors, radius, spacing, typo } from '../../theme';
import { ConditionLine } from './ConditionLine';
import { CategoryLabel, EmojiMark } from './CategoryLabel';
import { useGuideGroups } from './useGuideLayout';
import type { GuideEntry } from './guideGroups';
import { instructionPresentation } from './conditionText';
import { InstructionContentReview } from './InstructionContentReview';
import type { InstructionView } from './viewModel';
import { cardBody, itemWhen, usableKeywords, whenRuns } from './cardBody';
import { EmphasizedText } from './MustKeepBox';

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
// 체크리스트와 같은 표시 규칙: 맨 앞 번호를 떼고, 때·날짜를 위 줄로 올리고, 문장마다 줄을 나눈다.
function lineOf(entry: GuideEntry) {
  const { item, part } = entry;
  const presentation = instructionPresentation(part?.text ?? item.text, item.condition);
  const card = cardBody(presentation.text);
  const when = card.when ?? (part && part.index > 0 ? itemWhen(item.text) : null);
  return { entry, presentation, card, when, keywords: usableKeywords(entry.keywords, presentation.text) };
}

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
            {/* 때·날짜가 같은 안내는 때 줄을 한 번만 쓰고 그 아래에 글머리 기호로 나열한다. */}
            {whenRuns(group.items.map(lineOf), (line) => line.when).map((run) => {
              const keywords = run.entries.flatMap((line) => line.entry.keywords ?? []);
              const allInfo = run.entries.every((line) => line.entry.info);
              return (
                <View key={run.entries[0].entry.key} style={styles.run}>
                  {run.when ? <Text style={[styles.when, allInfo && styles.info]}>
                    {allInfo ? run.when : <EmphasizedText text={run.when} strongStyle={styles.keyword} keywords={usableKeywords(keywords, run.when)} />}
                  </Text> : null}
                  {run.entries.map(({ entry, presentation, card, keywords: lineKeywords }) => {
                    const { item, mark, part } = entry;
                    const first = !part || part.index === 0;
                    return (
                      <View key={entry.key} style={styles.entry}>
                        <Text style={[styles.bullet, entry.info && styles.info]} importantForAccessibility="no">•</Text>
                        {mark ? <EmojiMark mark={mark} size={20} /> : null}
                        <View style={styles.entryBody}>
                          {first && planId && item.review.needsReview && item.review.kind === 'content' ? <Badge label={item.review.label ?? '내용 확인'} tone="caution" /> : null}
                          {presentation.condition ? <ConditionLine condition={presentation.condition} /> : null}
                          {/* 설명(할 일이 없는 문장)은 숨기지 않고 회색으로 한 단계 낮춘다. 로즈 키워드는 AI가 고른 것만 칠한다. */}
                          <Text style={[styles.text, entry.info && styles.info]}>
                            {lineKeywords && !entry.info ? <EmphasizedText text={card.body} strongStyle={styles.keyword} keywords={lineKeywords} /> : card.body}
                          </Text>
                          {first && planId ? <InstructionContentReview planId={planId} item={item} /> : null}
                        </View>
                      </View>
                    );
                  })}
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
  run: { gap: 4, marginTop: spacing.sm },
  entry: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.xs },
  bullet: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, width: 14, textAlign: 'center', fontWeight: '800', color: colors.text },
  entryBody: { flex: 1, gap: 4 },
  line: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border },
  category: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.primary },
  important: { color: colors.caution },
  text: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.text },
  when: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '800', color: colors.text },
  keyword: { fontWeight: '800', color: colors.caution },
  info: { color: colors.textSub, fontWeight: '400' },
});
