import { StyleSheet, View } from 'react-native';
import { AppText as Text } from './AppText';

import { colors, fontSize, lineHeight, spacing } from '../theme';

/**
 * "라벨 | 값" 한 줄. 값이 없으면 지어내지 않고 "확인이 필요해요"로 보여 준다.
 * 좁은 화면이나 큰 글자에서는 값이 아래 줄로 내려간다.
 */
export function KeyValueRow({
  label,
  value,
  needsReview = false,
}: {
  label: string;
  value: string | null;
  needsReview?: boolean;
}) {
  const missing = value === null;
  return (
    <View
      style={styles.row}
      accessible
      accessibilityLabel={`${label}, ${missing ? '확인이 필요해요' : needsReview ? `${value} · 확인 필요` : value}`}
    >
      <Text style={styles.label}>{label}</Text>
      <Text style={[styles.value, (missing || needsReview) && styles.review]}>
        {missing ? '확인이 필요해요' : needsReview ? `${value} · 확인 필요` : value}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'baseline', columnGap: spacing.sm },
  label: {
    width: 76,
    fontSize: fontSize.body,
    lineHeight: lineHeight.heading,
    color: colors.textSub,
  },
  // 날짜·시간·장소처럼 꼭 봐야 하는 값이라 18px로 보여 준다.
  value: {
    flex: 1,
    minWidth: 140,
    fontSize: fontSize.heading,
    lineHeight: lineHeight.heading,
    fontWeight: '600',
    color: colors.text,
  },
  review: { color: colors.caution },
});
