import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from './AppText';

import { colors, radius, typo } from '../theme';
import { Icon, type IconName } from './Icon';

export type BadgeTone = 'primary' | 'caution' | 'success' | 'neutral' | 'danger' | 'solid';

const TONES: Record<BadgeTone, { bg: string; fg: string }> = {
  primary: { bg: colors.primarySoft, fg: colors.primary },
  caution: { bg: colors.cautionBg, fg: colors.caution },
  success: { bg: colors.successBg, fg: colors.primary },
  neutral: { bg: colors.surface, fg: colors.textSub },
  danger: { bg: colors.dangerBg, fg: colors.danger },
  solid: { bg: colors.primary, fg: colors.onPrimary },
};

/** 시안의 알약 칩. 아이콘을 함께 둘 수 있고, onPress를 주면 누를 수 있는 칩이 된다. */
export function Badge({
  label,
  tone = 'primary',
  icon,
  onPress,
  a11yHint,
}: {
  label: string;
  tone?: BadgeTone;
  icon?: IconName;
  onPress?: () => void;
  a11yHint?: string;
}) {
  const t = TONES[tone];
  const content = (
    <>
      {icon ? <Icon name={icon} size={18} color={t.fg} /> : null}
      <Text style={[styles.text, { color: t.fg }]}>{label}</Text>
    </>
  );
  if (onPress) {
    return (
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={label}
        accessibilityHint={a11yHint}
        onPress={onPress}
        hitSlop={8}
        style={({ pressed }) => [styles.base, { backgroundColor: t.bg }, pressed && styles.pressed]}
      >
        {content}
      </Pressable>
    );
  }
  return <View style={[styles.base, { backgroundColor: t.bg }]}>{content}</View>;
}

/** 확인이 필요한 값에 붙이는 로즈색 칩. 누르면 확인 화면으로 간다. */
export function ReviewBadge({ count, onPress }: { count?: number; onPress?: () => void }) {
  return (
    <Badge
      label={count && count > 1 ? `확인 필요 ${count}` : '확인 필요'}
      tone="caution"
      icon="priority-high"
      onPress={onPress}
      a11yHint={onPress ? '안내문에서 확인하는 화면으로 이동해요' : undefined}
    />
  );
}

const styles = StyleSheet.create({
  base: {
    alignSelf: 'flex-start',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    borderRadius: radius.chip,
    paddingHorizontal: 12,
    paddingVertical: 4,
  },
  pressed: { opacity: 0.8 },
  text: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700' },
});
