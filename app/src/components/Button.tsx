import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from './AppText';

import { buttonHeight, colors, radius, spacing, typo } from '../theme';
import { Icon, type IconName } from './Icon';

export type ButtonVariant = 'primary' | 'secondary' | 'outline' | 'danger' | 'kakao' | 'link';

const TEXT_COLOR: Record<ButtonVariant, string> = {
  primary: colors.onPrimary,
  secondary: colors.primary,
  outline: colors.primary,
  danger: colors.onPrimary,
  kakao: colors.onKakao,
  link: colors.text,
};

/**
 * 텍스트 라벨이 있는 큰 버튼. 눌리면 버튼 전체가 살짝 어두워진다.
 * - primary: 딥그린 / secondary: 연한 민트 / outline: 흰 바탕 + 테두리
 * - danger: 지우기처럼 되돌릴 수 없는 행동 / kakao: 카카오톡 공유
 * - link: 시안의 맨 아래 보조 행동(‘나중에 연결할게요’ 등). 글자만 보이지만 누르는 영역은 버튼과 같다.
 * - icon: 라벨 왼쪽 아이콘, trailingIcon: 라벨 오른쪽 아이콘(예: →)
 */
export function Button({
  label,
  onPress,
  variant = 'primary',
  size = 'default',
  disabled = false,
  hint,
  icon,
  trailingIcon,
}: {
  label: string;
  onPress: () => void;
  variant?: ButtonVariant;
  size?: 'default' | 'large';
  disabled?: boolean;
  hint?: string;
  icon?: IconName;
  trailingIcon?: IconName;
}) {
  const large = size === 'large';
  const color = disabled ? colors.textSub : TEXT_COLOR[variant];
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
        styles[variant],
        pressed && styles.pressed,
        disabled && variant !== 'link' && styles.disabled,
      ]}
    >
      <View style={styles.row}>
        {icon ? <Icon name={icon} size={20} color={color} /> : null}
        <Text style={[styles.text, large && styles.textLarge, variant === 'link' && styles.linkText, { color }]}>{label}</Text>
        {trailingIcon ? <Icon name={trailingIcon} size={20} color={color} /> : null}
      </View>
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
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: spacing.xs, flexShrink: 1 },
  large: { minHeight: buttonHeight + 4, borderRadius: radius.button },
  primary: { backgroundColor: colors.primary },
  secondary: { backgroundColor: colors.primarySoft },
  outline: { backgroundColor: colors.card, borderWidth: 1, borderColor: colors.border },
  danger: { backgroundColor: colors.danger },
  kakao: { backgroundColor: colors.kakao },
  link: { backgroundColor: 'transparent', minHeight: 48 },
  pressed: { opacity: 0.85 },
  disabled: { backgroundColor: colors.border, borderColor: colors.border },
  text: { flexShrink: 1, textAlign: 'center', fontSize: typo.heading.fontSize, fontWeight: '700' },
  textLarge: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight },
  linkText: { fontSize: typo.body.fontSize, fontWeight: '600' },
});
