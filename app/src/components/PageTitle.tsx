import type { ReactNode } from 'react';
import { StyleSheet, View } from 'react-native';
import { AppText as Text } from './AppText';

import { colors, typo } from '../theme';

/**
 * 화면 맨 위의 큰 제목(결론 한 문장)과 짧은 설명. 한 화면에 하나만 둔다.
 * eyebrow: 제목 위 상태 칩(시안의 ‘안심 보호 완료’, ‘곧 방문할 병원’)
 * title에 ReactNode를 주면 일부 글자만 강조할 수 있다(예: ‘3일’).
 */
export function PageTitle({
  title,
  subtitle,
  eyebrow,
  center = false,
}: {
  title: ReactNode;
  subtitle?: string | null;
  eyebrow?: ReactNode;
  center?: boolean;
}) {
  return (
    <View style={[styles.box, center && styles.center]}>
      {eyebrow}
      <Text accessibilityRole="header" style={[styles.title, center && styles.textCenter]}>
        {title}
      </Text>
      {subtitle ? <Text style={[styles.subtitle, center && styles.textCenter]}>{subtitle}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { paddingHorizontal: 4, paddingTop: 8, gap: 8 },
  center: { alignItems: 'center' },
  textCenter: { textAlign: 'center' },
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
