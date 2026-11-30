import type { ReactNode } from 'react';
import { ScrollView, StyleSheet, useWindowDimensions, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { colors, contentMaxWidth, spacing } from '../theme';
import { StorageNotice } from './StorageNotice';

/**
 * 화면 기본 틀. 내용은 스크롤되고, 넓은 화면(웹·태블릿)에서는 읽기 좋은 폭으로 가운데에 모인다.
 * footer를 주면 화면 아래에 고정되어(주요 버튼 자리) 스크롤해도 항상 보인다.
 */
export function Screen({
  children,
  scrollEnabled = true,
  footer,
}: {
  children: ReactNode;
  scrollEnabled?: boolean;
  footer?: ReactNode;
}) {
  const { width } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  return (
    <View style={styles.root}>
      <ScrollView
        removeClippedSubviews={false}
        style={styles.scroll}
        scrollEnabled={scrollEnabled}
        contentContainerStyle={[
          styles.content,
          { paddingHorizontal: width < 380 ? spacing.md : spacing.lg, paddingBottom: footer ? spacing.lg : spacing.xl + insets.bottom },
        ]}
        contentInsetAdjustmentBehavior="automatic"
        keyboardShouldPersistTaps="handled"
      >
        <StorageNotice />
        {children}
      </ScrollView>
      {footer ? (
        <View style={[styles.footer, { paddingBottom: spacing.md + insets.bottom }]}>
          <View style={styles.footerInner}>{footer}</View>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.background },
  scroll: { flex: 1, backgroundColor: colors.background },
  // 넓은 화면(웹·태블릿)에서는 가운데에 읽기 좋은 폭으로 모은다.
  content: { padding: spacing.md, gap: spacing.md, width: '100%', maxWidth: contentMaxWidth, alignSelf: 'center' },
  footer: {
    backgroundColor: colors.background,
    paddingTop: spacing.sm,
    paddingHorizontal: spacing.md,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  footerInner: { width: '100%', maxWidth: contentMaxWidth, alignSelf: 'center', gap: spacing.sm },
});
