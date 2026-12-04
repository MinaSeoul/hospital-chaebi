import { StyleSheet } from 'react-native';
import { AppText as Text } from './AppText';

import { colors, spacing, typo } from '../theme';

export function SectionTitle({ children }: { children: string }) {
  return (
    <Text accessibilityRole="header" style={styles.title}>
      {children}
    </Text>
  );
}

const styles = StyleSheet.create({
  title: {
    ...typo.headline,
    color: colors.text,
    marginTop: spacing.sm,
    paddingHorizontal: 4,
  },
});
