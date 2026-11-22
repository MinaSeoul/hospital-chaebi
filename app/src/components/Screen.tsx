import type { ReactNode } from 'react';
import { ScrollView, StyleSheet } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { colors, spacing } from '../theme';
export function Screen({ children, scrollEnabled = true }: {
    children: ReactNode;
    scrollEnabled?: boolean;
}) {
    const insets = useSafeAreaInsets();
    return (<ScrollView removeClippedSubviews={false} style={styles.scroll} scrollEnabled={scrollEnabled} contentContainerStyle={[styles.content, { paddingBottom: spacing.xl + insets.bottom }]} contentInsetAdjustmentBehavior="automatic">
      {children}
    </ScrollView>);
}
const styles = StyleSheet.create({
    scroll: { flex: 1, backgroundColor: colors.background },
    content: { padding: spacing.md, gap: spacing.md },
});
