import { StyleSheet, View } from 'react-native';
import { AppText as Text } from './AppText';

import { colors, fontSize, lineHeight, radius, spacing } from '../theme';
import { Icon } from './Icon';

/** 화면 위쪽의 한 줄 안내. 확인이 필요한 내용이 있을 때만 쓴다. 설명은 아이콘 아래에서 아이콘 왼쪽 끝에 맞춰 시작한다. */
export function Notice({ title, message }: { title: string; message?: string | null }) {
  return (
    <View
      style={styles.box}
      accessible
      accessibilityRole="alert"
      accessibilityLabel={message ? `${title}. ${message}` : title}
    >
      <View style={styles.head}>
        <Icon name="error-outline" size={24} color={colors.caution} />
        <Text style={styles.title}>{title}</Text>
      </View>
      {message ? <Text style={styles.message}>{message}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  box: {
    gap: 4,
    padding: spacing.md,
    borderRadius: radius.button,
    borderWidth: 1,
    borderColor: colors.cautionBorder,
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
  head: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.xs },
  title: {
    flex: 1,
    fontSize: fontSize.body,
    lineHeight: lineHeight.body,
    fontWeight: '700',
    color: colors.caution,
  },
  message: { fontSize: fontSize.caption, lineHeight: lineHeight.caption, color: colors.caution },
});
