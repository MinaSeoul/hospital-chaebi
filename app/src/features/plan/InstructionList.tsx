import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Card } from '../../components/Card';
import { EvidenceToggle } from '../../components/EvidenceToggle';
import { colors, fontSize, lineHeight, spacing } from '../../theme';
import type { InstructionView } from './viewModel';

const CHECK_SIZE = 26;

/**
 * 준비사항 목록. 한 장의 카드 안에서 구분선으로 나눈다.
 * - 금식·복약·주의사항은 분류 글자를 붉은색으로 표시해 다른 안내와 구분한다.
 * - 원문을 줄이거나 바꾸지 않고 그대로 보여 주며, 조건·예외는 따로 표시한다.
 * - 확인이 필요한 항목은 그 항목 아래에 주황색 안내 한 줄을 붙인다.
 * - isDone/onToggle을 주면 체크리스트로 동작한다.
 */
export function InstructionList({
  items,
  isDone,
  onToggle,
}: {
  items: InstructionView[];
  isDone?: (id: string) => boolean;
  onToggle?: (id: string) => void;
}) {
  const checkable = !!onToggle && !!isDone;

  return (
    <Card style={styles.card}>
      {items.map((item, idx) => {
        const checked = checkable ? isDone!(item.id) : false;
        const content = (
          <View style={styles.main}>
            {checkable ? (
              <View style={[styles.check, checked && styles.checkOn]}>
                {checked ? <Text style={styles.checkMark}>✓</Text> : null}
              </View>
            ) : null}
            <View style={styles.body}>
              <Text style={[styles.category, item.important && styles.categoryImportant]}>
                {item.categoryLabel}{checked ? ' · 완료' : ''}
              </Text>
              <Text
                style={[
                  styles.text,
                  item.important && styles.textImportant,
                  checked && styles.textDone,
                ]}
              >
                {item.text}
              </Text>
              {item.condition ? (
                <Text style={styles.condition}>해당하는 경우 · {item.condition}</Text>
              ) : null}
              {item.review.needsReview ? (
                <Text style={styles.review}>확인 필요 · {item.review.message}</Text>
              ) : null}
            </View>
          </View>
        );

        return (
          <View key={item.id} style={[styles.item, idx > 0 && styles.divider]}>
            {checkable ? (
              <Pressable
                accessibilityRole="checkbox"
                accessibilityState={{ checked }}
                accessibilityLabel={`${item.categoryLabel}, ${item.text}`}
                accessibilityHint={checked ? '누르면 확인을 취소해요' : '누르면 확인했다고 표시해요'}
                onPress={() => onToggle!(item.id)}
                style={({ pressed }) => pressed && styles.pressed}
              >
                {content}
              </Pressable>
            ) : (
              content
            )}
            <View style={checkable && styles.evidenceIndent}>
              <EvidenceToggle evidence={item.evidence} />
            </View>
          </View>
        );
      })}
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { paddingVertical: spacing.xs, paddingHorizontal: spacing.md },
  item: { paddingVertical: spacing.sm },
  divider: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border },
  pressed: { opacity: 0.85 },
  main: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.sm },
  body: { flex: 1, gap: 2 },
  category: {
    fontSize: fontSize.caption,
    lineHeight: lineHeight.caption,
    fontWeight: '700',
    color: colors.primary,
  },
  categoryImportant: { color: colors.caution },
  text: { fontSize: fontSize.body, lineHeight: lineHeight.body, color: colors.text },
  // 금식·복약·주의사항은 18px로 키운다. 나머지 안내는 기본 크기.
  textImportant: { fontSize: fontSize.heading, lineHeight: lineHeight.heading, fontWeight: '600' },
  textDone: { color: colors.textSub },
  condition: {
    fontSize: fontSize.caption,
    lineHeight: lineHeight.caption,
    fontWeight: '600',
    color: colors.text,
  },
  review: {
    fontSize: fontSize.caption,
    lineHeight: lineHeight.caption,
    fontWeight: '600',
    color: colors.caution,
  },
  check: {
    width: CHECK_SIZE,
    height: CHECK_SIZE,
    borderRadius: CHECK_SIZE / 2,
    borderWidth: 2,
    borderColor: colors.textSub,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 2,
  },
  checkOn: { backgroundColor: colors.success, borderColor: colors.success },
  checkMark: { color: colors.card, fontSize: fontSize.caption, fontWeight: '700' },
  evidenceIndent: { marginLeft: CHECK_SIZE + spacing.sm },
});
