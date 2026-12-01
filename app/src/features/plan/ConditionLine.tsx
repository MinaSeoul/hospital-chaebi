import { StyleSheet, View } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { colors, typo } from '../../theme';
import { conditionLabel } from './conditionText';

export function ConditionLine({ condition }: { condition: string }) {
  const label = conditionLabel(condition);
  return (
    <View style={styles.chip} accessible accessibilityLabel={`해당하는 경우: ${label}`}>
      <Text style={styles.text}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  chip: {
    alignSelf: 'flex-start', maxWidth: '100%',
    paddingHorizontal: 12, paddingVertical: 6, borderRadius: 999, backgroundColor: colors.primarySoft,
  },
  text: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.primary },
});
