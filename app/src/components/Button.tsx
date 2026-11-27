import { Pressable, StyleSheet } from 'react-native';
import { AppText as Text } from './AppText';

import { buttonHeight, colors, radius, spacing, typo } from '../theme';

/**
 * 텍스트 라벨이 있는 큰 버튼. 눌리면 버튼 전체가 살짝 어두워진다.
 * - primary: 파란 바탕 / secondary: 연한 파랑 / outline: 흰 바탕 + 테두리
 * - size="large": 안내·일정 흐름에서 쓰는 56px 버튼 (글자 20px)
 */
export function Button({
  label,
  onPress,
  variant = 'primary',
  size = 'default',
  disabled = false,
  hint,
}: {
  label: string;
  onPress: () => void;
  variant?: 'primary' | 'secondary' | 'outline';
  size?: 'default' | 'large';
  disabled?: boolean;
  hint?: string;
}) {
  const large = size === 'large';
  const textColor = variant === 'primary' ? colors.onPrimary : colors.primary;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityHint={hint}
      accessibilityState={{ disabled }}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => [
        styles.base,
        large && styles.large,
        variant === 'primary' && styles.primary,
        variant === 'secondary' && styles.secondary,
        variant === 'outline' && styles.outline,
        pressed && styles.pressed,
        disabled && styles.disabled,
      ]}
    >
      <Text
        style={[
          styles.text,
          large && styles.textLarge,
          { color: disabled ? colors.textSub : textColor },
        ]}
      >
        {label}
      </Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    minHeight: buttonHeight,
    borderRadius: radius.button,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.sm,
    alignItems: 'center',
    justifyContent: 'center',
  },
  large: { minHeight: buttonHeight, borderRadius: 14 },
  primary: { backgroundColor: colors.primary },
  secondary: { backgroundColor: colors.primarySoft },
  outline: { backgroundColor: colors.card, borderWidth: 1.5, borderColor: colors.border },
  pressed: { opacity: 0.85 },
  disabled: { backgroundColor: colors.border, borderColor: colors.border },
  text: { fontSize: typo.heading.fontSize, fontWeight: '700' },
  textLarge: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight },
});
