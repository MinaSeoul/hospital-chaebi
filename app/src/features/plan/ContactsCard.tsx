import { StyleSheet, Text, View } from 'react-native';

import { Card } from '../../components/Card';
import { colors, fontSize, lineHeight, spacing } from '../../theme';
import type { ContactView } from './viewModel';

/** 문의처. 번호는 길게 눌러 복사할 수 있도록 선택 가능한 글자로 보여 준다. */
export function ContactsCard({ contacts }: { contacts: ContactView[] }) {
  if (contacts.length === 0) return null;
  return (
    <Card>
      {contacts.map((c, idx) => (
        <View key={`${c.label}-${idx}`} style={[styles.item, idx > 0 && styles.divider]}>
          <Text style={styles.label}>{c.label}</Text>
          <Text selectable style={styles.value}>
            {c.value}
          </Text>
          {c.review.needsReview ? (
            <Text style={styles.review}>확인 필요 · {c.review.message}</Text>
          ) : null}
        </View>
      ))}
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
  review: {
    fontSize: fontSize.caption,
    lineHeight: lineHeight.caption,
    fontWeight: '600',
    color: colors.caution,
  },
});
