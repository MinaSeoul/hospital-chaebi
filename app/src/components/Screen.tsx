import type { ReactNode } from 'react';
import { ScrollView, StyleSheet } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { colors, spacing } from '../theme';
export function Screen({ children, scrollEnabled = true }: {
    children: ReactNode;
    scrollEnabled?: boolean;
}) {
    const insets = useSafeAreaInsets();
    return (<ScrollView style={styles.scroll} scrollEnabled={scrollEnabled} contentContainerStyle={[styles.content, { paddingBottom: spacing.xl + insets.bottom }]} contentInsetAdjustmentBehavior="automatic">
      {children}
    </ScrollView>);
}
const styles = StyleSheet.create({
    scroll: { flex: 1, backgroundColor: colors.background },
    // 넓은 화면(웹·태블릿)에서는 가운데에 읽기 좋은 폭으로 모은다.
    content: { padding: spacing.md, gap: spacing.md, width: '100%', maxWidth: 720, alignSelf: 'center' },
});
