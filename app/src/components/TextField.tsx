import type { ReactNode } from 'react';
import { Pressable, StyleSheet, TextInput, View } from 'react-native';
import { AppText as Text } from './AppText';

import { colors, MAX_FONT_SCALE, radius, shadow, spacing, typo } from '../theme';
import { Badge } from './Badge';
import { Icon, type IconName } from './Icon';

/**
 * 입력 항목 카드 (시안 ui_08_1). 흰 카드 안에 아이콘 라벨 + 필수(*)/선택 표시, 그 아래 입력 칸과 도움말.
 * 라벨은 입력 중에도 항상 보인다.
 */
export function FieldCard({
  label,
  icon,
  required = false,
  badge,
  hint,
  children,
  showMark = true,
}: {
  label: string;
  icon?: IconName;
  required?: boolean;
  /** 필수(*)·선택 표시를 보일지 */
  showMark?: boolean;
  /** 라벨 오른쪽 칩 (예: ‘안내문에서 읽었어요’) */
  badge?: string | null;
  hint?: string | null;
  children: ReactNode;
}) {
  return (
    <View style={styles.card}>
      <View style={styles.labelRow} accessible accessibilityLabel={`${label}${!showMark ? '' : required ? ', 필수' : ', 선택'}`}>
        {icon ? <Icon name={icon} size={24} /> : null}
        <Text style={styles.label}>
          {label}
          {!showMark ? null : required ? <Text style={styles.required}> *</Text> : <Text style={styles.optional}> (선택)</Text>}
        </Text>
        {badge ? <Badge label={badge} icon="auto-awesome" tone="success" /> : null}
      </View>
      {children}
      {hint ? (
        <View style={styles.hint}>
          <Icon name="info-outline" size={18} color={colors.textSub} />
          <Text style={styles.hintText}>{hint}</Text>
        </View>
      ) : null}
    </View>
  );
}

/** 글자를 직접 입력하는 칸. 위에 이름표를 항상 보여 주고, 글씨는 18px로 크게 쓴다. */
export function TextField({
  label,
  value,
  onChangeText,
  placeholder,
  required = false,
  multiline = false,
  maxLength = 100,
  icon,
  hint,
  badge,
  suggestions,
}: {
  label: string;
  value: string;
  onChangeText: (text: string) => void;
  placeholder?: string;
  required?: boolean;
  multiline?: boolean;
  maxLength?: number;
  icon?: IconName;
  hint?: string | null;
  badge?: string | null;
  /** 눌러서 바로 채우는 빠른 입력 칩 */
  suggestions?: string[];
}) {
  return (
    <FieldCard label={label} icon={icon} required={required} badge={badge} hint={hint}>
      <TextInput
        accessibilityLabel={`${label}${required ? ', 필수' : ''}`}
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={colors.textSub}
        multiline={multiline}
        maxFontSizeMultiplier={MAX_FONT_SCALE}
        maxLength={maxLength}
        style={[styles.input, multiline && styles.multiline]}
      />
      {suggestions?.length ? (
        <View style={styles.chips}>
          {suggestions.map((text) => (
            <Pressable key={text} accessibilityRole="button" accessibilityLabel={`${text} 넣기`} onPress={() => onChangeText(text)}
              style={({ pressed }) => [styles.chip, value === text && styles.chipOn, pressed && styles.pressed]}>
              <Icon name="add" size={18} color={value === text ? colors.onPrimary : colors.primary} />
              <Text style={[styles.chipText, value === text && styles.chipTextOn]}>{text}</Text>
            </Pressable>
          ))}
        </View>
      ) : null}
    </FieldCard>
  );
}

const styles = StyleSheet.create({
  card: { gap: spacing.sm, padding: 20, borderRadius: 20, backgroundColor: colors.card, ...shadow.card },
  labelRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: spacing.xs },
  label: { flexShrink: 1, fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.text },
  required: { color: colors.danger },
  optional: { fontSize: typo.small.fontSize, fontWeight: '600', color: colors.textSub },
  input: {
    minHeight: 56,
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderRadius: radius.button,
    borderWidth: 1.5,
    fontFamily: 'Pretendard',
    borderColor: '#71877D',
    backgroundColor: colors.surface,
    fontSize: typo.body.fontSize,
    color: colors.text,
  },
  multiline: { minHeight: 104, textAlignVertical: 'top' },
  hint: { flexDirection: 'row', alignItems: 'flex-start', gap: 6 },
  hintText: { flex: 1, fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.xs },
  chip: { flexDirection: 'row', alignItems: 'center', gap: 4, minHeight: 44, paddingHorizontal: 14, borderRadius: radius.button, backgroundColor: colors.surface },
  chipOn: { backgroundColor: colors.primary },
  pressed: { opacity: 0.85 },
  chipText: { fontSize: typo.small.fontSize, fontWeight: '700', color: colors.primary },
  chipTextOn: { color: colors.onPrimary },
});
