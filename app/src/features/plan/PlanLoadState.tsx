import { useRouter } from 'expo-router';
import { ActivityIndicator, StyleSheet, View } from 'react-native';

import { Badge } from '../../components/Badge';
import { StatusHero } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { Screen } from '../../components/Screen';
import { colors, spacing } from '../../theme';
import { planErrorKindOf } from './planErrors';

/**
 * 결과를 불러오는 중이거나 불러오지 못했을 때 보여 주는 화면 (시안 ui_11_5, ui_11_6, ui_05_1).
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
      <View style={styles.center}>
        <StatusHero icon="hourglass-top" shape="square" title="안내문을 불러오고 있어요" message="조금만 기다려 주세요" />
        <ActivityIndicator size="large" color={colors.primary} />
      </View>
    );
  }
  const kind = planErrorKindOf(errorMessage);
  const home = <Button label="홈으로" icon="home" size="large" variant={kind === 'missing' ? 'primary' : 'secondary'} onPress={() => router.navigate('/')} />;
  return (
    <Screen footer={kind === 'expired' ? <>
      <Button label="다시 찍기" icon="photo-camera" size="large" onPress={() => router.navigate('/upload')} />
      {home}
    </> : kind === 'missing' ? home : <>
      <Button label={kind === 'saving' ? '다시 확인' : '다시 시도'} icon="replay" size="large" onPress={onRetry} />
      {home}
    </>}>
      <StatusHero
        icon={kind === 'expired' ? 'event-busy' : kind === 'saving' ? 'hourglass-top' : kind === 'missing' ? 'description' : 'wifi-off'}
        tone={kind === 'saving' ? 'primary' : 'danger'}
        shape="square"
        title={kind === 'expired' ? '결과 보관 기간이 지났어요' : kind === 'saving' ? '결과를 저장하고 있어요'
          : kind === 'missing' ? '결과를 볼 수 없어요' : '결과를 불러오지 못했어요'}
        message={errorMessage ?? '결과를 불러오지 못했어요.'}
      />
      {kind === 'saving' ? <View style={styles.badge}><Badge label="분석 중" icon="sync" tone="primary" /></View> : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  center: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.md,
    padding: spacing.lg,
    backgroundColor: colors.background,
  },
  badge: { alignItems: 'center' },
});
