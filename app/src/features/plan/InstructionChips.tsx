import { StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Icon, type IconName } from '../../components/Icon';
import { colors, radius, spacing, typo } from '../../theme';
import type { InstructionView } from './viewModel';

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
      {items.map((item) => (
        <View key={item.id} style={[styles.chip, item.important && styles.important]}
          accessible accessibilityLabel={`${item.categoryLabel}, ${item.text}${item.review.needsReview ? ', 확인 필요' : ''}`}>
          <Icon name={ICON[item.categoryLabel] ?? 'check-circle-outline'} size={22} color={item.important ? colors.caution : colors.primary} />
          <Text style={[styles.text, item.important && styles.importantText]}>{item.text}</Text>
        </View>
      ))}
    </View>
  );
}

export function instructionIcon(category: string): IconName {
  return ICON[category] ?? 'check-circle-outline';
}

const styles = StyleSheet.create({
  list: { gap: spacing.xs, alignItems: 'flex-start' },
  chip: {
    flexDirection: 'row', alignItems: 'flex-start', gap: 6, maxWidth: '100%',
    paddingHorizontal: spacing.sm, paddingVertical: 6, borderRadius: radius.button, backgroundColor: colors.surface,
  },
  important: { backgroundColor: colors.cautionBg },
  text: { flexShrink: 1, fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '600', color: colors.text },
  importantText: { color: colors.caution },
});
