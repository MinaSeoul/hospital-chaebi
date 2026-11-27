import { StyleSheet, View } from 'react-native';
import { AppText as Text } from './AppText';

import { colors, typo } from '../theme';

/** 화면 맨 위의 큰 제목(결론 한 문장)과 짧은 설명. 한 화면에 하나만 둔다. */
export function PageTitle({ title, subtitle }: { title: string; subtitle?: string | null }) {
  return (
    <View style={styles.box}>
      <Text accessibilityRole="header" style={styles.title}>
        {title}
      </Text>
      {subtitle ? <Text style={styles.subtitle}>{subtitle}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { paddingHorizontal: 4, paddingTop: 8, gap: 8 },
  title: {
    fontSize: typo.display.fontSize,
    lineHeight: typo.display.lineHeight,
    fontWeight: '700',
    color: colors.text,
  },
  subtitle: {
    fontSize: typo.body.fontSize,
    lineHeight: typo.body.lineHeight,
    color: colors.textSub,
  },
});
