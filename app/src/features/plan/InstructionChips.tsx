import { tidyText } from './tidyText';
import { StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Badge } from '../../components/Badge';
import { Icon, type IconName } from '../../components/Icon';
import { colors, radius, spacing, typo } from '../../theme';
import { stripListMarks } from './tidyText';
import type { InstructionView } from './viewModel';
import { ReferenceInstructions } from './ReferenceInstructions';
import { isChecklistTask } from './instructionAttention';

const ICON: Record<string, IconName> = {
  금식: 'restaurant',
  복약: 'medication',
  준비물: 'badge',
  '접수·도착': 'schedule',
  주의사항: 'warning',
};

/** 준비사항을 짧은 칩 목록으로 (시안 ui_10_2 안내문 요약). 금식·복약·주의는 로즈색. */
export function InstructionChips({ items }: { items: InstructionView[] }) {
  return (
    <View style={styles.list}>
      {items.filter(isChecklistTask).map((item) => (
        <View key={item.id} style={[styles.chip, item.important && styles.important]}
          accessible accessibilityLabel={`${item.categoryLabel}, ${stripListMarks(item.text)}${item.review.needsReview ? `, ${item.review.label}. ${item.review.message}` : ''}`}>
          <Icon name={ICON[item.categoryLabel] ?? 'check-circle-outline'} size={22} color={item.important ? colors.caution : colors.primary} />
          <View style={styles.body}>
            <Text style={[styles.text, item.important && styles.importantText]}>{stripListMarks(item.text)}</Text>
            {item.review.needsReview ? <>
              <Badge label={item.review.label ?? '내용 확인'} tone={item.review.kind === 'link' ? 'primary' : 'caution'} />
              {item.review.kind === 'content' ? <Text style={styles.reason}>{item.review.message}</Text> : null}
            </> : null}
          </View>
        </View>
      ))}
      <ReferenceInstructions items={items} />
    </View>
  );
}

export function instructionIcon(category: string): IconName {
  return ICON[category] ?? 'check-circle-outline';
}

const styles = StyleSheet.create({
  body: { flex: 1, gap: spacing.xs },
  reason: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub },
  list: { gap: spacing.xs, alignItems: 'flex-start' },
  chip: {
    flexDirection: 'row', alignItems: 'flex-start', gap: 6, maxWidth: '100%',
    paddingHorizontal: spacing.sm, paddingVertical: 6, borderRadius: radius.button, backgroundColor: colors.surface,
  },
  important: { backgroundColor: colors.cautionBg },
  text: { flexShrink: 1, fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '600', color: colors.text },
  importantText: { color: colors.caution },
});
