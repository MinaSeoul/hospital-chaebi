import { StyleSheet, TextInput, View } from 'react-native';
import { AppText as Text } from './AppText';

import { colors, radius, typo } from '../theme';

/** 글자를 직접 입력하는 칸. 위에 이름표를 항상 보여 주고, 글씨는 18px로 크게 쓴다. */
export function TextField({
  label,
  value,
  onChangeText,
  placeholder,
  required = false,
  multiline = false,
  maxLength = 100,
}: {
  label: string;
  value: string;
  onChangeText: (text: string) => void;
  placeholder?: string;
  required?: boolean;
  multiline?: boolean;
  maxLength?: number;
}) {
  return (
    <View style={styles.box}>
      <Text style={styles.label}>
        {label}
        <Text style={required ? styles.required : styles.optional}>{required ? '  꼭 필요해요' : '  (안 써도 돼요)'}</Text>
      </Text>
      <TextInput
        accessibilityLabel={label}
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={colors.textSub}
        multiline={multiline}
        maxLength={maxLength}
        style={[styles.input, multiline && styles.multiline]}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  box: { gap: 8 },
  label: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.text },
  required: { fontSize: typo.small.fontSize, fontWeight: '700', color: colors.primary },
  optional: { fontSize: typo.small.fontSize, fontWeight: '600', color: colors.textSub },
  input: {
    minHeight: 56,
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderRadius: radius.button,
    borderWidth: 1.5,
    fontFamily: 'Pretendard',
    borderColor: '#71877D',
    backgroundColor: colors.card,
    fontSize: typo.body.fontSize,
    color: colors.text,
  },
  multiline: { minHeight: 104, textAlignVertical: 'top' },
});
