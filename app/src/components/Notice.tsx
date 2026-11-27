import { StyleSheet, View } from 'react-native';
import { AppText as Text } from './AppText';

import { colors, fontSize, lineHeight, radius, spacing } from '../theme';

/** 화면 위쪽의 한 줄 안내. 확인이 필요한 내용이 있을 때만 쓴다. */
export function Notice({ title, message }: { title: string; message?: string | null }) {
  return (
    <View
      style={styles.box}
      accessible
      accessibilityRole="alert"
      accessibilityLabel={message ? `${title}. ${message}` : title}
    >
      <Text style={styles.icon}>!</Text>
      <View style={styles.body}>
        <Text style={styles.title}>{title}</Text>
        {message ? <Text style={styles.message}>{message}</Text> : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  box: {
    flexDirection: 'row',
    gap: spacing.sm,
    padding: spacing.md,
    borderRadius: radius.button,
    backgroundColor: colors.cautionBg,
  },
  icon: {
    width: 22,
    height: 22,
    borderRadius: 11,
    overflow: 'hidden',
    textAlign: 'center',
    lineHeight: 22,
    fontSize: fontSize.caption,
    fontWeight: '700',
    color: colors.cautionBg,
    backgroundColor: colors.caution,
    marginTop: 1,
  },
  body: { flex: 1, gap: 2 },
  title: {
    fontSize: fontSize.body,
    lineHeight: lineHeight.body,
    fontWeight: '700',
    color: colors.caution,
  },
  message: { fontSize: fontSize.caption, lineHeight: lineHeight.caption, color: colors.caution },
});
