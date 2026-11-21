import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { Screen } from '../../components/Screen';
import { colors, fontSize, lineHeight, spacing } from '../../theme';

/** 결과를 불러오는 중이거나 불러오지 못했을 때 보여 주는 화면 */
export function PlanLoadState({
  status,
  errorMessage,
  onRetry,
}: {
  status: 'loading' | 'error';
  errorMessage: string | null;
  onRetry: () => void;
}) {
  if (status === 'loading') {
    return (
      <View style={styles.center} accessibilityLiveRegion="polite">
        <ActivityIndicator size="large" color={colors.primary} />
        <Text style={styles.text}>불러오고 있어요</Text>
      </View>
    );
  }
  return (
    <Screen>
      <Card>
        <Text style={styles.title}>{errorMessage ?? '결과를 불러오지 못했어요.'}</Text>
        <Button label="다시 시도" onPress={onRetry} />
      </Card>
    </Screen>
  );
}

const styles = StyleSheet.create({
  center: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.md,
    backgroundColor: colors.background,
  },
  text: { fontSize: fontSize.body, color: colors.textSub },
  title: {
    fontSize: fontSize.body,
    lineHeight: lineHeight.body,
    fontWeight: '700',
    color: colors.text,
  },
});
