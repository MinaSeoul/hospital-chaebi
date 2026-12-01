import { useState } from 'react';
import { Pressable, StyleSheet } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { Icon } from '../../components/Icon';
import { colors, minTouchSize, typo } from '../../theme';

export function useOpenSet() {
  const [opened, setOpened] = useState<ReadonlySet<string>>(new Set());
  const toggle = (id: string) => setOpened((cur) => {
    const next = new Set(cur);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    return next;
  });
  return { isOpen: (id: string) => opened.has(id), toggle };
}

export function OriginalToggle({ open, onPress }: { open: boolean; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ expanded: open }}
      accessibilityLabel={open ? '원문 접기' : '원문 보기'} onPress={onPress} hitSlop={8} style={styles.toggle}>
      <Text style={styles.text}>{open ? '원문 접기' : '원문 보기'}</Text>
      <Icon name={open ? 'expand-less' : 'expand-more'} size={26} />
    </Pressable>
  );
}

export const originalStyles = StyleSheet.create({
  original: {
    fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub,
    padding: 12, borderRadius: 12, backgroundColor: colors.surface,
  },
  kept: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
});

const styles = StyleSheet.create({
  toggle: { flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-start', minHeight: minTouchSize, gap: 2 },
  text: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.primary },
});
