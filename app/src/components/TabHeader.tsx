import { StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { colors, contentMaxWidth, spacing } from '../theme';
import { AppText as Text } from './AppText';

/**
 * 탭 화면 상단 헤더. 화면 이름만 왼쪽 기준선에 굵게 둔다.
 * 배경은 화면 배경과 같은 색이고 구분선이 없어 본문과 이어져 보인다. 최상위 탭이라 뒤로 가기는 없다.
 * 좌우 여백은 본문(Screen)과 같아서 제목과 본문의 왼쪽 선이 맞는다.
 */
export function TabHeader({ title }: { title: string }) {
  const insets = useSafeAreaInsets();
  return (
    <View style={[styles.bar, { paddingTop: insets.top }]}>
      <View style={styles.inner}>
        <Text accessibilityRole="header" style={styles.title} numberOfLines={1}>{title}</Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  bar: { backgroundColor: colors.background },
  inner: {
    minHeight: 56, justifyContent: 'center',
    width: '100%', maxWidth: contentMaxWidth, alignSelf: 'center', paddingHorizontal: spacing.lg,
  },
  title: { fontSize: 24, lineHeight: 34, fontWeight: '700', color: colors.primary },
});
