import { StyleSheet, View } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import type { ReactNode } from 'react';
import { colors, spacing, typo } from '../../theme';
import { conditionLabel } from './conditionText';

export function ConditionLine({ condition }: { condition: string }) {
  const label = conditionLabel(condition);
  return (
    <View style={styles.chip} accessible accessibilityLabel={`해당하는 경우: ${label}`}>
      <Text style={styles.text}>{label}</Text>
    </View>
  );
}

/** 문장 앞머리에서 떼어 온 때·날짜(‘수술 전날 (12월 3일 목요일)’)를 카드 머리에 원문 그대로 보여 준다. */
export function WhenLine({ children }: { children: ReactNode }) {
  return (
    <View style={styles.when}>
      <Text style={styles.whenText} accessible={false} importantForAccessibility="no" accessibilityElementsHidden>📅</Text>
      <Text style={styles.whenText}>{children}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  when: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  whenText: { ...typo.body, flexShrink: 1, fontWeight: '800', color: colors.text },
  chip: {
    alignSelf: 'flex-start', maxWidth: '100%',
    paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, backgroundColor: colors.primarySoft,
  },
  text: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.primary },
});
