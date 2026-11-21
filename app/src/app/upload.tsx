import { StyleSheet, Text, View } from 'react-native';

import { colors, fontSize, spacing } from '../theme';

/**
 * 안내문 촬영·수동 가림·업로드 화면 자리. (정백팀 담당)
 * 업로드가 끝나면 결과 화면으로 이동한다: router.push(`/result/${planId}`)
 */
export default function Upload() {
  return (
    <View style={styles.container}>
      <Text style={styles.text}>촬영·가림·업로드 화면이 들어올 자리예요.</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: spacing.lg, justifyContent: 'center' },
  text: { fontSize: fontSize.body, color: colors.textSub, textAlign: 'center' },
});
