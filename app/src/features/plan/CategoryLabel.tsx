import { StyleSheet, View, type StyleProp, type TextStyle } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import type { LayoutMark } from '../../api/guideLayoutCore';

const HIDDEN = { accessible: false, importantForAccessibility: 'no', accessibilityElementsHidden: true } as const;
const PROHIBIT_RED = '#E0242B';

/**
 * 휴대폰 기본 이모지. 금지 안내(금식 🍚, 금주 🍺, 화장 금지 💄 등)는 이모지 위에 빨간 X를 겹친다.
 * 휴대폰 이모지에는 이런 금지 그림이 없어서 직접 겹쳐 그린다. 꾸밈이라 화면 읽기에서는 건너뛴다.
 */
export function EmojiMark({ mark, size }: { mark: LayoutMark; size: number }) {
  const box = { width: size * 1.3, height: size * 1.3 };
  const bar = { width: size * 1.05, height: Math.max(3, Math.round(size * 0.16)) };
  return (
    <View style={[styles.mark, box]} {...HIDDEN}>
      <Text style={{ fontSize: size, lineHeight: size * 1.3 }}>{mark.emoji}</Text>
      {mark.prohibited ? <>
        <View style={[styles.bar, bar, { transform: [{ rotate: '45deg' }] }]} />
        <View style={[styles.bar, bar, { transform: [{ rotate: '-45deg' }] }]} />
      </> : null}
    </View>
  );
}

/** ‘🏥 접수·도착’처럼 이모지와 묶음 제목을 나란히 보여 준다. */
export function CategoryLabel({ mark, label, style }: {
  mark: LayoutMark;
  label: string;
  style?: StyleProp<TextStyle>;
}) {
  const size = StyleSheet.flatten(style)?.fontSize ?? 16;
  return (
    <View style={styles.row}>
      <EmojiMark mark={mark} size={size} />
      <Text style={[style, styles.label]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 6, flexShrink: 1 },
  label: { flex: 0, flexShrink: 1 },
  mark: { alignItems: 'center', justifyContent: 'center' },
  bar: {
    position: 'absolute', borderRadius: 2, backgroundColor: PROHIBIT_RED,
    borderWidth: 1, borderColor: '#FFFFFF',
  },
});
