import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { colors, radius, typo } from '../../theme';

/**
 * 설정에서 고르는 선택 칩. 고른 것은 초록 테두리·배경에 ✓로, 안 고른 것은 흰 바탕으로 보여 준다.
 * single이면 하나만 고르는 라디오, 아니면 여러 개를 고르는 체크박스다.
 */
export function ChoiceChips<T extends string>({ options, selected, onToggle, single = false, label }: {
  options: readonly { id: T; label: string }[];
  selected: readonly T[];
  onToggle: (id: T) => void;
  single?: boolean;
  /** 화면 읽기 프로그램이 읽을 묶음 이름. 예: “읽는 속도” */
  label: string;
}) {
  return (
    <View style={styles.chips} accessibilityRole={single ? 'radiogroup' : undefined} accessibilityLabel={label}>
      {options.map(option => {
        const on = selected.includes(option.id);
        return (
          <Pressable
            key={option.id}
            accessibilityRole={single ? 'radio' : 'checkbox'}
            accessibilityState={single ? { selected: on } : { checked: on }}
            accessibilityLabel={`${label} ${option.label}`}
            onPress={() => onToggle(option.id)}
            style={({ pressed }) => [styles.chip, on && styles.chipOn, pressed && styles.pressed]}
          >
            <Text style={[styles.text, on && styles.textOn]}>{on ? '✓  ' : ''}{option.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  chip: {
    // 글자가 커지면 한 줄에 다 못 들어가 자연스럽게 다음 줄로 넘어간다.
    flexBasis: 104,
    flexGrow: 1,
    minHeight: 56,
    paddingHorizontal: 8,
    borderRadius: radius.button,
    borderWidth: 1.5,
    borderColor: colors.border,
    backgroundColor: colors.card,
    alignItems: 'center',
    justifyContent: 'center',
  },
  chipOn: { borderColor: colors.primary, backgroundColor: colors.primarySoft },
  text: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.text },
  textOn: { color: colors.primary },
  pressed: { opacity: 0.85 },
});
