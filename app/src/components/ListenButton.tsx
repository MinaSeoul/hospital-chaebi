import { Platform, Pressable, StyleSheet } from 'react-native';
import { AppText as Text } from './AppText';

import { colors, radius, typo } from '../theme';
import { Icon } from './Icon';

/** 화면 오른쪽 위의 "듣기" 버튼. 모든 화면에서 같은 자리에 둔다. */
export function ListenButton({ onPress }: { onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel="듣기"
      accessibilityHint="이 화면의 내용을 읽어 주는 화면으로 이동해요"
      onPress={onPress}
      hitSlop={6}
      style={({ pressed }) => [styles.base, pressed && styles.pressed]}
    >
      <Icon name="record-voice-over" size={20} />
      <Text style={styles.text}>듣기</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    minHeight: 44,
    marginRight: Platform.OS === 'ios' ? 0 : 8,
    paddingHorizontal: 14,
    borderRadius: radius.chip,
    // iOS는 헤더 오른쪽 버튼을 시스템이 둥근 판으로 감싸 주므로, 안쪽에 또 배경을 깔면 2겹으로 보인다.
    backgroundColor: Platform.OS === 'ios' ? 'transparent' : colors.primarySoft,
    flexDirection: 'row',
    gap: 4,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pressed: { opacity: 0.8 },
  text: { fontSize: typo.small.fontSize, fontWeight: '700', color: colors.primary },
});
