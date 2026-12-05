import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Badge } from '../../components/Badge';
import { SectionHeader } from '../../components/Blocks';
import { Icon } from '../../components/Icon';
import { Button } from '../../components/Button';
import { cardPadding, colors, radius, shadow, spacing, typo } from '../../theme';
import { ConditionLine, WhenLine } from './ConditionLine';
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
import { CategoryLabel, EmojiMark } from './CategoryLabel';
import { useGuideGroups } from './useGuideLayout';
import type { GuideEntry } from './guideGroups';
import { cardBody, itemWhen, usableKeywords, whenRuns } from './cardBody';
import { checkEntries, entryDone, partToggles } from './partChecks';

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
  const original = useOpenSet();

  const groups = useGuideGroups(checkable);

  const easyText = (item: InstructionView) => {
    const contentReview = item.contentReview?.needsReview ?? (item.review.needsReview && item.review.kind === 'content');
    return contentReview ? null : plain?.get(item.id)?.plainText ?? null;
  };
  // 쉬운 말을 보여 주는 안내는 자르지 않고 첫 조각 자리에 통째로 보여 준다(쉬운 말은 원문 조각과 글자가 다르다).
  const visible = (entry: GuideEntry) => !(entry.part && entry.part.index > 0 && easyText(entry.item));
  // 체크칸은 병원에 가져갈 준비물에만 둔다. 다른 안내·주의사항은 읽기만 한다.
  const checks = checkEntries(groups).filter(visible);
  const done = checks.filter((e) => entryDone(isDone, e)).length;

  // 한 줄에 보여 줄 글. 쉬운 말이 있으면 자르지 않은 쉬운 말, 아니면 원문 조각.
  const lineOf = (entry: GuideEntry) => {
    const { item } = entry;
    const easy = easyText(item);
    const part = easy ? null : entry.part;
    const presentation = instructionPresentation(easy ?? part?.text ?? item.text, item.condition);
    const card = cardBody(presentation.text);
    // 자른 뒤 조각에는 원문 앞머리의 때·날짜를 그대로 붙여, 다른 상자로 옮겨져도 언제 할 일인지 보이게 한다.
    const when = card.when ?? (part && part.index > 0 ? itemWhen(item.text) : null);
    return { easy, part, presentation, card, when };
  };

  // 상자 안의 한 줄. 준비물이면 체크칸, 아니면 글머리 기호. 설명은 회색 글자. 묶음 이모지와 다른 이모지가 맞을 때만 이모지를 둔다.
  // 때·날짜 줄은 같은 때끼리 묶어 위에 한 번만 쓰므로 여기서는 그리지 않는다.
  const renderItem = (entry: GuideEntry, groupTitle: string) => {
    const { item, mark } = entry;
    const { easy, part, presentation, card, when } = lineOf(entry);
    const guide = plain?.get(item.id);
    const shown = presentation.text;
    const keywords = usableKeywords(entry.keywords, shown);
    const checkable = entry.bring && !entry.info;
    const checked = checkable && entryDone(isDone, { ...entry, part });
    const toggle = () => (part ? partToggles(isDone, item.id, part.index, part.count) : [item.id]).forEach(onToggle);
    const open = original.isOpen(item.id);
    const badges = item.review.needsReview || checked;
    const lineStyle = styles.entry;
    const a11y = `${groupTitle}${item.review.needsReview ? `, ${item.review.label ?? '내용 확인'}` : ''}, ${presentation.condition ? `해당하는 경우 ${presentation.condition}, ` : ''}${when && !shown.includes(when) ? `${when}, ` : ''}${shown}`;
    const content = (
      <>
        {checkable ? (
          <View style={[styles.box, checked && styles.boxOn]}>
            <Icon name="check" size={24} color={checked ? colors.primary : colors.border} />
          </View>
        ) : <Text style={styles.bullet} importantForAccessibility="no">•</Text>}
        {mark ? <EmojiMark mark={mark} size={22} /> : null}
        <View style={styles.content}>
          {badges ? (
            <View style={styles.badges}>
              {item.review.needsReview ? <Badge label={item.review.label ?? '내용 확인'} tone={item.review.kind === 'link' ? 'neutral' : 'caution'} /> : null}
              {/* 체크 전 상태는 빈 체크칸이 이미 보여 주므로, 배지는 챙긴 뒤에만 둔다. */}
              {checked ? <Badge label="완료" tone="success" /> : null}
            </View>
          ) : null}
          {presentation.condition ? <ConditionLine condition={presentation.condition} /> : null}
          <Text style={[styles.text, checked && styles.textDone]}>
            {checked ? card.body : <EmphasizedText text={card.body} strongStyle={styles.keyword} keywords={keywords} />}
          </Text>
        </View>
      </>
    );
    if (entry.info) {
      // 환자가 할 일이 없는 설명: 숨기지 않고, 체크칸 없이 한 단계 낮춰 보여 준다.
      return (
        <View key={entry.key} style={lineStyle}>
          <View style={styles.row}>
            <Text style={[styles.bullet, styles.infoText]} importantForAccessibility="no">•</Text>
            {mark ? <EmojiMark mark={mark} size={22} /> : null}
            <View style={styles.content}>
              <Text style={styles.infoText}>{card.body}</Text>
            </View>
          </View>
        </View>
      );
    }
    return (
      <View key={entry.key} style={lineStyle}>
        {checkable ? (
          <Pressable
            accessibilityRole="checkbox"
            accessibilityState={{ checked }}
            accessibilityLabel={a11y}
            accessibilityHint={checked ? '누르면 체크를 취소해요' : '누르면 챙겼다고 표시해요'}
            onPress={toggle}
            style={({ pressed }) => [styles.row, pressed && styles.pressed]}
          >
            {content}
          </Pressable>
        ) : (
          <View accessible accessibilityLabel={a11y} style={styles.row}>{content}</View>
        )}
        {/* 원문 보기·내용 확인은 안내 하나에 한 번만(첫 조각 자리에) 둔다. */}
        {part && part.index > 0 ? null : <>
          {easy ? <OriginalToggle open={open} onPress={() => original.toggle(item.id)} /> : null}
          {easy && open ? <Text style={originalStyles.original}>{tidyText(item.text)}</Text> : null}
          {guide && !easy && guide.reason !== SAME_AS_ORIGINAL ? <Text style={originalStyles.kept}>원문 그대로예요</Text> : null}
          {item.review.needsReview && item.review.message ? <Text style={styles.review}>{item.review.message}</Text> : null}
          {sourcePlanId ? <InstructionContentReview planId={sourcePlanId} item={item} /> : null}
          {item.review.needsReview && onReview && (!sourcePlanId || item.linkReview?.needsReview)
            ? <Button label={item.review.kind === 'link' ? '일정 선택하기' : '안내 내용 확인하기'} variant="outline" onPress={onReview} /> : null}
        </>}
      </View>
    );
  };

  return (
    <View style={styles.wrap}>
      <ReferenceInstructions items={[...items, ...referenceItems]} />
      {(grouped || title) && checkable.length > 0 ? (
        <SectionHeader title={grouped ? '일정 전에 챙길 안내' : title!}
          right={checks.length ? <Badge label={`준비물 ${done}/${checks.length}`} tone="success" /> : undefined}
          sub={checks.length ? '체크칸은 준비물에만 있어요. 챙긴 준비물을 눌러 주세요' : undefined} />
      ) : null}
      {/* 같은 묶음(예: 접수·도착)의 안내는 제목 하나 아래 한 상자로 모은다. 묶음은 서버 AI가 정하고, 못 받으면 종류별로 묶는다. */}
      {groups.map((group) => {
        const entries = group.items.filter(visible);
        if (!entries.length) return null;
        return (
          <View key={group.key} style={styles.item}>
            <CategoryLabel mark={group} label={group.title}
              style={[styles.category, !grouped && entries.some(({ item }) => item.important) && styles.categoryImportant]} />
            <View style={styles.divider} />
            {/* 때·날짜가 같은 안내(‘수술 전날’ 두 줄)는 때 줄을 한 번만 쓰고 그 아래에 글머리 기호로 나열한다. */}
            {whenRuns(entries, (e) => lineOf(e).when).map((run, runIndex) => {
              const keywords = run.when ? run.entries.flatMap((e) => e.keywords ?? []) : [];
              const allInfo = run.entries.every((e) => e.info);
              return (
                <View key={run.entries[0].key} style={[styles.run, runIndex > 0 && styles.entryLine]}>
                  {run.when ? (
                    <WhenLine>{allInfo ? <Text style={styles.infoText}>{run.when}</Text>
                      : <EmphasizedText text={run.when} strongStyle={styles.keyword} keywords={usableKeywords(keywords, run.when)} />}</WhenLine>
                  ) : null}
                  {run.entries.map((entry) => renderItem(entry, group.title))}
                </View>
              );
            })}
          </View>
        );
      })}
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
  run: { gap: spacing.sm },
  entry: { gap: spacing.sm },
  bullet: { ...typo.body, width: 16, textAlign: 'center', fontWeight: '800', color: colors.text },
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
  infoText: { ...typo.body, color: colors.textSub },
});
