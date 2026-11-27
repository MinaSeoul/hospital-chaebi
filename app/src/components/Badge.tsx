import { StyleSheet, View } from 'react-native';
import { AppText as Text } from './AppText';

import { colors, radius, typo } from '../theme';

export type BadgeTone = 'primary' | 'caution' | 'success';

const TONES: Record<BadgeTone, { bg: string; fg: string }> = {
  primary: { bg: colors.primarySoft, fg: colors.primary },
  caution: { bg: colors.cautionBg, fg: colors.caution },
  success: { bg: colors.successBg, fg: colors.primary },
};

/** 작은 알약 라벨. 꼭 필요한 곳(확인 필요, 완료)에만 쓴다. */
export function Badge({ label, tone = 'primary' }: { label: string; tone?: BadgeTone }) {
  const t = TONES[tone];
  return (
    <View style={[styles.base, { backgroundColor: t.bg }]}>
      <Text style={[styles.text, { color: t.fg }]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  base: {
    alignSelf: 'flex-start',
    borderRadius: radius.chip,
    paddingHorizontal: 10,
    paddingVertical: 2,
  },
  text: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700' },
});
