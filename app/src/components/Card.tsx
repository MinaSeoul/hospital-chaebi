import type { ReactNode } from 'react';
import { StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';

import { cardPadding, colors, radius, shadow } from '../theme';

/** 둥근 모서리의 흰 카드. 안쪽 구성은 사용하는 쪽에서 정한다. */
export function Card({
  children,
  style,
}: {
  children: ReactNode;
  style?: StyleProp<ViewStyle>;
}) {
  return <View style={[styles.base, style]}>{children}</View>;
}

const styles = StyleSheet.create({
  base: {
    backgroundColor: colors.card,
    borderRadius: radius.card,
    padding: cardPadding,
    ...shadow.card,
  },
});
