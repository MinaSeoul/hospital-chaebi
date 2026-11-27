import { Alert, Linking, Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Card } from '../../components/Card';
import { colors, fontSize, lineHeight, radius, spacing } from '../../theme';
import type { ContactView } from './viewModel';

/** 전화번호로 보이는 값이면 전화 걸기에 쓸 번호(숫자와 +)를 돌려주고, 아니면 null. */
function toDialNumber(value: string): string | null {
  const text = value.trim();
  if (!/^[+\d][\d\s\-().]*$/.test(text)) return null;
  const digits = text.replace(/[^\d+]/g, '');
  return digits.replace(/\D/g, '').length >= 7 ? digits : null;
}

async function dial(number: string) {
  try {
    await Linking.openURL(`tel:${number}`);
  } catch {
    Alert.alert('전화를 걸 수 없어요', '이 기기에서는 전화 앱을 열 수 없어요. 번호를 직접 눌러 주세요.');
  }
}

/** 문의처. 전화번호는 눌러서 바로 전화 앱으로 연결한다. */
export function ContactsCard({ contacts }: { contacts: ContactView[] }) {
  if (contacts.length === 0) return null;
  return (
    <Card>
      {contacts.map((c, idx) => {
        const dialNumber = toDialNumber(c.value);
        return (
          <View key={`${c.label}-${idx}`} style={[styles.item, idx > 0 && styles.divider]}>
            <Text style={styles.label}>{c.label}</Text>
            {dialNumber ? (
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={`${c.label} ${c.value} 전화 걸기`}
                onPress={() => void dial(dialNumber)}
                style={({ pressed }) => [styles.callRow, pressed && styles.pressed]}
              >
                <Text style={styles.value}>{c.value}</Text>
                <View style={styles.callChip}>
                  <Text style={styles.callChipText}>전화 걸기</Text>
                </View>
              </Pressable>
            ) : (
              <Text selectable style={styles.value}>
                {c.value}
              </Text>
            )}
            {c.review.needsReview ? (
              <Text style={styles.review}>확인 필요 · {c.review.message}</Text>
            ) : null}
          </View>
        );
      })}
    </Card>
  );
}

const styles = StyleSheet.create({
  item: { gap: 2 },
  divider: {
    marginTop: spacing.md,
    paddingTop: spacing.md,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.border,
  },
  label: { fontSize: fontSize.caption, lineHeight: lineHeight.caption, color: colors.textSub },
  value: {
    fontSize: fontSize.title,
    lineHeight: lineHeight.title,
    fontWeight: '700',
    color: colors.text,
  },
  callRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
    minHeight: 52,
    borderRadius: radius.button,
  },
  pressed: { backgroundColor: colors.primarySoft },
  callChip: {
    backgroundColor: colors.primarySoft,
    borderRadius: radius.chip,
    paddingHorizontal: spacing.md,
    paddingVertical: 8,
  },
  callChipText: { fontSize: fontSize.caption, fontWeight: '700', color: colors.primary },
  review: {
    fontSize: fontSize.caption,
    lineHeight: lineHeight.caption,
    fontWeight: '600',
    color: colors.caution,
  },
});
