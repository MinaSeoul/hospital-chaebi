import { Link } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';

import { API_MOCK_MODE } from '../api/plans';
import { DEFAULT_MOCK_ID } from '../mocks';
import { VARIANT_LINKS } from '../mocks/variants';
import { colors, fontSize, minTouchSize, spacing } from '../theme';

/** 시작 화면 (자리표시). 실제 디자인은 UI 프로토타입에서 정한다. */
export default function Home() {
  return (
    <View style={styles.container}>
      <Text style={styles.title}>병원 안내문을 찍어 올리면{'\n'}일정과 준비사항을 정리해 드려요</Text>

      <Link href="/upload" style={[styles.button, styles.primary]}>
        안내문 올리기
      </Link>

      {/* 개발용: 목 데이터 모드에서만 예시 결과로 바로 이동 */}
      <Link href={`/result/${DEFAULT_MOCK_ID}`} style={[styles.button, styles.secondary]}>
        예시 결과 보기 (개발용)
      </Link>

      {__DEV__ && API_MOCK_MODE ? (
        <View style={styles.devBox}>
          <Text style={styles.devTitle}>개발용: 누락값·확인 필요 예시</Text>
          {VARIANT_LINKS.map((v) => (
            <Link key={v.id} href={`/result/${v.id}`} style={[styles.button, styles.secondary]}>
              {v.label}
            </Link>
          ))}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: spacing.lg, justifyContent: 'center', gap: spacing.md },
  title: { fontSize: fontSize.title, fontWeight: '700', color: colors.text, marginBottom: spacing.lg },
  button: {
    minHeight: minTouchSize,
    lineHeight: minTouchSize,
    textAlign: 'center',
    fontSize: fontSize.body,
    fontWeight: '700',
    borderRadius: 12,
    overflow: 'hidden',
  },
  devBox: { gap: spacing.sm, marginTop: spacing.md },
  devTitle: { fontSize: fontSize.caption, fontWeight: '700', color: colors.textSub },
  primary: { backgroundColor: colors.primary, color: colors.onPrimary },
  secondary: { backgroundColor: colors.background, color: colors.primary, borderWidth: 1, borderColor: colors.border },
});
