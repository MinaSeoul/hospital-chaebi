import { Alert, Linking, Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Card } from '../../components/Card';
import { Icon } from '../../components/Icon';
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

/** 문의처 (시안 ui_05_2 콜센터 카드). 전화번호는 ‘전화 연결’로 바로 전화 앱을 연다. */
export function ContactsCard({ contacts, onReview }: { contacts: ContactView[]; onReview?: () => void }) {
  if (contacts.length === 0) return null;
  return (
    <Card style={styles.card}>
      {contacts.map((c, idx) => {
        const dialNumber = toDialNumber(c.value);
        return (
          <View key={`${c.label}-${idx}`} style={[styles.item, idx > 0 && styles.divider]}>
            <View style={styles.icon}><Icon name="call" size={26} /></View>
            <View style={styles.body}>
              <Text style={styles.label}>{c.label}</Text>
              <Text selectable style={styles.value}>{c.value}</Text>
              {c.review.needsReview ? <Text style={styles.review}>내용 확인 · {c.review.message}</Text> : null}
            </View>
            {c.review.needsReview && onReview ? (
              <Pressable accessibilityRole="button" accessibilityLabel={`${c.label} 원문 확인`}
                onPress={onReview} style={styles.callButton}>
                <Text style={styles.callText}>원문 확인</Text>
              </Pressable>
            ) : dialNumber ? (
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={`${c.label} ${c.value} 전화 연결`}
                onPress={() => void dial(dialNumber)}
                style={({ pressed }) => [styles.callButton, pressed && styles.pressed]}
              >
                <Text style={styles.callText}>전화 연결</Text>
              </Pressable>
            ) : null}
          </View>
        );
      })}
    </Card>
  );
}

/** 문의처 가운데 처음 나오는 전화번호 (확인 화면의 ‘병원에 전화하기’) */
export function firstDialNumber(contacts: ContactView[]): { label: string; number: string; value: string } | null {
  for (const c of contacts) {
    if (c.review.needsReview) continue;
    const number = toDialNumber(c.value);
    if (number) return { label: c.label, number, value: c.value };
  }
  return null;
}

export { dial };

const styles = StyleSheet.create({
  card: { paddingVertical: spacing.md, paddingHorizontal: spacing.md },
  item: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  divider: {
    marginTop: spacing.sm,
    paddingTop: spacing.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.border,
  },
  icon: { width: 52, height: 52, borderRadius: 14, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center' },
  body: { flex: 1, gap: 2 },
  label: { fontSize: fontSize.caption, lineHeight: lineHeight.caption, color: colors.textSub },
  value: { fontSize: fontSize.heading, lineHeight: lineHeight.heading, fontWeight: '700', color: colors.text },
  callButton: { minHeight: 52, paddingHorizontal: spacing.md, borderRadius: radius.button, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' },
  pressed: { opacity: 0.8 },
  callText: { fontSize: fontSize.body, fontWeight: '700', color: colors.primary },
  review: {
    fontSize: fontSize.caption,
    lineHeight: lineHeight.caption,
    fontWeight: '600',
    color: colors.caution,
  },
});
