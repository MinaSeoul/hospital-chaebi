import { router } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';

import { Button } from '../components/Button';
import { DEFAULT_MOCK_ID } from '../mocks';
import { colors, fontSize, spacing } from '../theme';

/** 시작 화면 (자리표시). 실제 디자인은 UI 프로토타입에서 정한다. */
export default function Home() {
  return (
    <View style={styles.container}>
      <Text style={styles.title}>병원 안내문을 찍어 올리면{'\n'}일정과 준비사항을 정리해 드려요</Text>

      <Button label="안내문 올리기" onPress={() => router.push('/upload')} />

      {/* 개발용: 실제 업로드 화면이 연결되기 전까지 예시 결과로 바로 이동 */}
      <Button
        label="예시 결과 보기 (개발용)"
        variant="secondary"
        onPress={() => router.push(`/result/${DEFAULT_MOCK_ID}`)}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: spacing.lg, justifyContent: 'center', gap: spacing.md },
  title: { fontSize: fontSize.title, fontWeight: '700', color: colors.text, marginBottom: spacing.lg },
});
