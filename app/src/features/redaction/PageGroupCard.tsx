import { Image, Pressable, StyleSheet, View } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { Icon } from '../../components/Icon';
import { colors, minTouchSize, radius, spacing, typo } from '../../theme';
import { documentPageGroups, setContinuation, type CapturedPage } from './sessionStore';

/** 두 번째 사진부터, 앞 사진에 이어지는 장인지 새 안내문인지 고른다. */
export function PageGroupCard({ pages }: { pages: readonly CapturedPage[] }) {
  if (pages.length < 2) return null;
  const groups = documentPageGroups(pages);
  return (
    <View style={styles.card}>
      <View style={styles.head}>
        <Icon name="collections-bookmark" size={26} color={colors.primary} />
        <Text accessibilityRole="header" style={styles.title}>같은 안내문인가요?</Text>
      </View>
      <Text style={styles.sub}>이어지는 장이면 ‘다음 장’을 눌러 주세요.</Text>

      {pages.slice(1).map((page, i) => {
        const n = i + 2;
        const joined = !!page.continuesPrevious;
        const prevDoc = groups.findIndex((g) => g.includes(i)) + 1;
        return (
          <View key={page.id} style={styles.row}>
            <View style={styles.rowHead}>
              <Image source={{ uri: page.source.uri }} style={styles.mini} />
              <Text style={styles.rowTitle}>{n}번 사진은</Text>
            </View>
            <View style={styles.choices} accessibilityRole="radiogroup">
              <Choice label={`안내문 ${prevDoc}의 다음 장이에요`} on={joined} onPress={() => setContinuation(page.id, true)} />
              <Choice label="새 안내문이에요" on={!joined} onPress={() => setContinuation(page.id, false)} />
            </View>
          </View>
        );
      })}
    </View>
  );
}

function Choice({ label, on, onPress }: { label: string; on: boolean; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="radio" accessibilityState={{ checked: on }} onPress={onPress}
      style={[styles.choice, on && styles.choiceOn]}>
      <Icon name={on ? 'radio-button-checked' : 'radio-button-unchecked'} size={22} color={on ? colors.onPrimary : colors.primary} />
      <Text style={[styles.choiceText, on && styles.choiceTextOn]}>{label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: colors.primarySoft, borderRadius: radius.card, padding: spacing.md, gap: spacing.sm },
  head: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  title: { flexShrink: 1, fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '800', color: colors.primary },
  sub: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.text },
  row: { gap: spacing.xs, padding: spacing.sm, borderRadius: radius.button, backgroundColor: colors.card },
  rowHead: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  mini: { width: 36, height: 46, borderRadius: 6, backgroundColor: colors.surface },
  rowTitle: { flex: 1, marginLeft: 4, fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.text },
  choices: { gap: spacing.xs },
  choice: {
    minHeight: minTouchSize, flexDirection: 'row', alignItems: 'center', gap: spacing.xs,
    paddingHorizontal: spacing.md, borderRadius: radius.button, borderWidth: 1.5, borderColor: colors.primary, backgroundColor: colors.card,
  },
  choiceOn: { backgroundColor: colors.primary },
  choiceText: { flexShrink: 1, fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.primary },
  choiceTextOn: { color: colors.onPrimary },
});
