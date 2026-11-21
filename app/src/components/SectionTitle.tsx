import { StyleSheet, Text } from 'react-native';

import { colors, fontSize, lineHeight, spacing } from '../theme';

export function SectionTitle({ children }: { children: string }) {
  return (
    <Text accessibilityRole="header" style={styles.title}>
      {children}
    </Text>
  );
}

const styles = StyleSheet.create({
  title: {
    fontSize: fontSize.heading,
    lineHeight: lineHeight.heading,
    fontWeight: '700',
    color: colors.text,
    marginTop: spacing.sm,
    paddingHorizontal: 4,
  },
});
