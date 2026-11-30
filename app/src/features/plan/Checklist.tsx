import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Button } from '../../components/Button';
import { Badge } from '../../components/Badge';
import { SectionHeader } from '../../components/Blocks';
import { Icon } from '../../components/Icon';
import { colors, radius, shadow, spacing, typo } from '../../theme';
import { EmphasizedText } from './MustKeepBox';
import type { InstructionView } from './viewModel';
import { ReferenceInstructions } from './ReferenceInstructions';
import { isChecklistTask, needsInstructionAction } from './instructionAttention';
import { InstructionContentReview } from './InstructionContentReview';

/** 준비 완료와 내용 확인은 별도로 처리한다. 참고 안내는 완료 집계에서 제외한다. */
export function Checklist({
  items,
  isDone,
  onToggle,
  title = '방문 전 준비 체크리스트',
  onReview,
  sourcePlanId,
}: {
  items: InstructionView[];
  isDone: (id: string) => boolean;
  onToggle: (id: string) => void;
  title?: string | null;
  onReview?: () => void;
  sourcePlanId?: string;
}) {
  const tasks = items.filter(isChecklistTask);
  const done = tasks.filter((i) => isDone(i.id)).length;
  return (
    <View style={styles.wrap}>
      {title && tasks.length ? (
        <SectionHeader
          title={title}
          right={<Badge label={`${done}/${tasks.length} 완료`} tone="success" />}
          sub="터치해서 챙긴 항목을 체크해 보세요"
        />
      ) : null}
      {tasks.map((item) => {
        const checked = isDone(item.id);
        return (
          <View key={item.id} style={styles.group}>
            <Pressable
              accessibilityRole="checkbox"
              accessibilityState={{ checked }}
              accessibilityLabel={`${item.categoryLabel}${item.review.needsReview ? `, ${item.review.label}` : ''}, ${item.text}`}
              accessibilityHint={checked ? '누르면 확인을 취소해요' : '누르면 챙겼다고 표시해요'}
              onPress={() => onToggle(item.id)}
              style={({ pressed }) => [styles.item, pressed && styles.pressed]}
            >
              <View style={styles.top}>
                <View style={[styles.box, checked && styles.boxOn]}>
                  <Icon name="check" size={24} color={checked ? colors.primary : colors.border} />
                </View>
                <Text style={[styles.category, item.important && styles.categoryImportant]}>{item.categoryLabel}</Text>
                {item.review.needsReview ? <Badge label={item.review.label ?? "내용 확인"} tone={item.review.kind === "link" ? "primary" : "caution"} /> : null}
                <Badge label={checked ? '완료' : '준비 전'} tone={checked ? 'success' : 'neutral'} />
              </View>
              <Text style={[styles.text, checked && styles.textDone]}>
                {/* 챙긴 항목은 강조를 거두고 회색으로 둔다 */}
                {checked ? item.text : <EmphasizedText text={item.text} strongStyle={styles.keyword} />}
              </Text>
              {item.condition ? <Text style={styles.condition}>해당하는 경우 · {item.condition}</Text> : null}
            </Pressable>
            {item.review.needsReview ? <View style={styles.reason}>
              <Text style={styles.condition}>{item.review.message}</Text>
          </View> : null}
          {sourcePlanId ? <InstructionContentReview planId={sourcePlanId} item={item} /> : null}
          </View>
        );
      })}
      {onReview && tasks.some(needsInstructionAction) ? <Button label="확인이 필요한 준비사항 보기" variant="outline" onPress={onReview} /> : null}
      <ReferenceInstructions items={items} />
    </View>
  );
}

const styles = StyleSheet.create({
  group: { gap: spacing.xs },
  reason: { paddingHorizontal: spacing.md, gap: spacing.xs },
  wrap: { gap: spacing.sm },
  item: {
    gap: spacing.xs, minHeight: 72,
    padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.card, ...shadow.card,
  },
  pressed: { opacity: 0.85 },
  top: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.xs },
  box: { width: 36, height: 36, borderRadius: 10, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' },
  boxOn: { backgroundColor: colors.successBg },
  category: { flex: 1, fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.primary },
  categoryImportant: { color: colors.caution },
  text: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '500', color: colors.text },
  keyword: { fontWeight: '800', color: colors.caution },
  textDone: { color: colors.textSub },
  condition: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '600', color: colors.text },
});
