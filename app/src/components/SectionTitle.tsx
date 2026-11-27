import { StyleSheet } from 'react-native';
import { AppText as Text } from './AppText';

import { colors, spacing } from '../theme';

export function SectionTitle({ children }: { children: string }) {
  return (
    <Text accessibilityRole="header" style={styles.title}>
      {children}
    </Text>
  );
}

const styles = StyleSheet.create({
  title: {
    fontSize: 24,
    lineHeight: 34,
    fontWeight: '700',
    color: colors.text,
    marginTop: spacing.sm,
    paddingHorizontal: 4,
  },
});
