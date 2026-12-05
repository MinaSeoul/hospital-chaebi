import { StyleSheet, View, type StyleProp, type TextStyle } from 'react-native';

import { AppText as Text } from '../../components/AppText';

/** 안내 종류마다 제목 앞에 붙이는 휴대폰 기본 이모지. 색이 있어 종류를 한눈에 구분하게 한다. */
const CATEGORY_EMOJI: Record<string, string> = {
  fasting: '🍽️',
  medication: '💊',
  bring: '🎒',
  caution: '⚠️',
  arrival: '🏥',
  care: '🏠',
};

export function categoryEmoji(category: string | null | undefined): string {
  return (category && CATEGORY_EMOJI[category]) || '📌';
}

/**
 * ‘💊 복약’처럼 이모지와 종류 이름을 나란히 보여 준다.
 * 이모지는 꾸밈이라 화면 읽기 프로그램에서는 건너뛰고 종류 이름만 읽는다.
 */
export function CategoryLabel({ category, label, style }: {
  category: string | null | undefined;
  label: string;
  style?: StyleProp<TextStyle>;
}) {
  return (
    <View style={styles.row}>
      <Text style={[style, styles.emoji]} accessible={false} importantForAccessibility="no" accessibilityElementsHidden>
        {categoryEmoji(category)}
      </Text>
      <Text style={[style, styles.label]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 6, flexShrink: 1 },
  emoji: { flex: 0 },
  label: { flex: 0, flexShrink: 1 },
});
