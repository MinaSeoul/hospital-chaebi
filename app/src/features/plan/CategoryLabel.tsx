import { StyleSheet, View, type StyleProp, type TextStyle } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { instructionEmoji } from './categoryEmoji';

const HIDDEN = { accessible: false, importantForAccessibility: 'no', accessibilityElementsHidden: true } as const;
const PROHIBIT_RED = '#E0242B';

/**
 * 금지 표시: 휴대폰 기본 이모지 위에 빨간 X를 겹친다(금식 🍚, 금주 🍺, 화장 금지 💄 등).
 * 휴대폰 이모지에는 이런 금지 그림이 없어서 직접 겹쳐 그린다.
 */
function ProhibitedMark({ emoji, size }: { emoji: string; size: number }) {
  const bar = { width: size * 1.05, height: Math.max(3, Math.round(size * 0.16)) };
  return (
    <View style={[styles.mark, { width: size * 1.3, height: size * 1.3 }]} {...HIDDEN}>
      <Text style={{ fontSize: size, lineHeight: size * 1.3 }}>{emoji}</Text>
      <View style={[styles.bar, bar, { transform: [{ rotate: '45deg' }] }]} />
      <View style={[styles.bar, bar, { transform: [{ rotate: '-45deg' }] }]} />
    </View>
  );
}

/**
 * ‘🪪 준비물’처럼 안내 내용에 맞는 이모지와 종류 이름을 나란히 보여 준다(금지 안내는 이모지 위에 빨간 X).
 * 이모지는 꾸밈이라 화면 읽기 프로그램에서는 건너뛰고 종류 이름만 읽는다.
 */
export function CategoryLabel({ category, label, text, style }: {
  category: string | null | undefined;
  label: string;
  /** 이모지를 고를 안내 내용 */
  text: string;
  style?: StyleProp<TextStyle>;
}) {
  const { emoji, prohibited } = instructionEmoji(category, text);
  const size = StyleSheet.flatten(style)?.fontSize ?? 16;
  return (
    <View style={styles.row}>
      {prohibited ? <ProhibitedMark emoji={emoji} size={size + 2} /> : <Text style={[style, styles.emoji]} {...HIDDEN}>{emoji}</Text>}
      <Text style={[style, styles.label]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 6, flexShrink: 1 },
  emoji: { flex: 0 },
  label: { flex: 0, flexShrink: 1 },
  mark: { alignItems: 'center', justifyContent: 'center' },
  bar: {
    position: 'absolute', borderRadius: 2, backgroundColor: PROHIBIT_RED,
    borderWidth: 1, borderColor: '#FFFFFF',
  },
});
