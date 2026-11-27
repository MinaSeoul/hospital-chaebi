import { useRouter } from 'expo-router';
import { ActivityIndicator, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { Screen } from '../../components/Screen';
import { colors, fontSize, lineHeight, spacing } from '../../theme';
import { planErrorKindOf } from './planErrors';

/**
 * 결과를 불러오는 중이거나 불러오지 못했을 때 보여 주는 화면.
 * 다시 불러도 소용없는 오류(만료·없음)에서는 "다시 시도" 대신 갈 곳을 안내한다.
 */
export function PlanLoadState({
  status,
  errorMessage,
  onRetry,
}: {
  status: 'loading' | 'error';
  errorMessage: string | null;
  onRetry: () => void;
}) {
  const router = useRouter();
  if (status === 'loading') {
    return (
      <View style={styles.center} accessibilityLiveRegion="polite">
        <ActivityIndicator size="large" color={colors.primary} />
        <Text style={styles.text}>불러오고 있어요</Text>
      </View>
    );
  }
  const kind = planErrorKindOf(errorMessage);
  return (
    <Screen>
      <Card>
        <Text style={styles.title}>{errorMessage ?? '결과를 불러오지 못했어요.'}</Text>
        {kind === 'expired' ? (
          <Button label="안내문 찍기" onPress={() => router.navigate('/upload')} />
        ) : kind === 'missing' ? (
          <Button label="홈으로" onPress={() => router.navigate('/')} />
        ) : (
          <Button label={kind === 'saving' ? '다시 확인' : '다시 시도'} onPress={onRetry} />
        )}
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
