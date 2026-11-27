import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from './AppText';

import type { EvidenceView } from '../features/plan/viewModel';
import { colors, fontSize, lineHeight, radius, spacing } from '../theme';

/**
 * "원문 보기" 텍스트 링크. 눌러서 근거가 된 원문 구절을 펼친다.
 * 원본 이미지 확인 화면은 다른 담당이므로 여기서는 원문 글자만 다룬다.
 */
export function EvidenceToggle({ evidence }: { evidence: EvidenceView[] }) {
  const [open, setOpen] = useState(false);
  if (evidence.length === 0) return null;

  return (
    <View style={styles.wrap}>
      <Pressable
        accessibilityRole="button"
        accessibilityState={{ expanded: open }}
        accessibilityLabel={open ? '원문 접기' : '원문 보기'}
        onPress={() => setOpen((v) => !v)}
        hitSlop={8}
        style={({ pressed }) => [styles.link, pressed && styles.pressed]}
      >
        <Text style={styles.linkText}>{open ? '📄  원문 접기' : '📄  원문 보기'}</Text>
      </Pressable>
      {open ? (
        <View style={styles.quotes}>
          {evidence.map((e) => (
            <View key={e.id} style={styles.quote}>
              <Text style={styles.quoteText}>{e.text}</Text>
              {e.sourceLabel ? <Text style={styles.quoteSource}>{e.sourceLabel}</Text> : null}
            </View>
          ))}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.xs, marginTop: spacing.xs },
  // 글자 링크는 눌러야 한다는 것이 잘 보이지 않아, 테두리가 있는 작은 버튼으로 보여 준다.
  link: { alignSelf: 'flex-start', minHeight: 44, paddingHorizontal: 14, borderRadius: radius.button, borderWidth: 1.5, borderColor: colors.primary, justifyContent: 'center' },
  pressed: { opacity: 0.8 },
  linkText: { fontSize: fontSize.body, fontWeight: '700', color: colors.primary },
  quotes: { gap: spacing.xs },
  quote: {
    padding: spacing.sm,
    borderRadius: radius.button,
    backgroundColor: colors.background,
    gap: 2,
  },
  quoteText: { fontSize: fontSize.body, lineHeight: lineHeight.body, color: colors.text },
  quoteSource: { fontSize: fontSize.caption, lineHeight: lineHeight.caption, color: colors.textSub },
});
