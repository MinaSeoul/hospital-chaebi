import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';

import { Badge } from '../../components/Badge';
import { SectionHeader } from '../../components/Blocks';
import { Icon } from '../../components/Icon';
import { colors, radius, shadow, spacing, typo } from '../../theme';
import { EmphasizedText } from './MustKeepBox';
import type { InstructionView } from './viewModel';

/**
 * 방문 전 준비 체크리스트 (시안 ui_06_2). 항목마다 흰 카드.
 * 첫 줄: 네모 체크 · 분류(‘준비물’) · (‘확인 필요’ 칩) · ‘완료 / 준비 전’ 칩. 그 아래 본문은 카드 폭을 모두 쓴다.
 * 원문은 줄이거나 바꾸지 않고 그대로 보여 주며, 때와 금지·중단 표현만 딥로즈 굵은 글씨로 돋보이게 한다.
 */
export function Checklist({
  items,
  isDone,
  onToggle,
  title = '방문 전 준비 체크리스트',
}: {
  items: InstructionView[];
  isDone: (id: string) => boolean;
  onToggle: (id: string) => void;
  title?: string | null;
}) {
  const done = items.filter((i) => isDone(i.id)).length;
  return (
    <View style={styles.wrap}>
      {title ? (
        <SectionHeader
          title={title}
          right={<Badge label={`${done}/${items.length} 완료`} tone="success" />}
          sub="터치해서 챙긴 항목을 체크해 보세요"
        />
      ) : null}
      {items.map((item) => {
        const checked = isDone(item.id);
        return (
          <Pressable
            key={item.id}
            accessibilityRole="checkbox"
            accessibilityState={{ checked }}
            accessibilityLabel={`${item.categoryLabel}${item.review.needsReview ? ', 확인 필요' : ''}, ${item.text}`}
            accessibilityHint={checked ? '누르면 확인을 취소해요' : '누르면 챙겼다고 표시해요'}
            onPress={() => onToggle(item.id)}
            style={({ pressed }) => [styles.item, pressed && styles.pressed]}
          >
            <View style={styles.top}>
              <View style={[styles.box, checked && styles.boxOn]}>
                <Icon name="check" size={24} color={checked ? colors.primary : colors.border} />
              </View>
              <Text style={[styles.category, item.important && styles.categoryImportant]}>{item.categoryLabel}</Text>
              {item.review.needsReview ? <Badge label="확인 필요" tone="caution" /> : null}
              <Badge label={checked ? '완료' : '준비 전'} tone={checked ? 'success' : 'neutral'} />
            </View>
            <Text style={[styles.text, checked && styles.textDone]}>
              {/* 챙긴 항목은 강조를 거두고 회색으로 둔다 */}
              {checked ? item.text : <EmphasizedText text={item.text} strongStyle={styles.keyword} />}
            </Text>
            {item.condition ? <Text style={styles.condition}>해당하는 경우 · {item.condition}</Text> : null}
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.sm },
  item: {
    gap: spacing.xs, minHeight: 72,
    padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.card, ...shadow.card,
  },
  pressed: { opacity: 0.85 },
  top: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs },
  box: { width: 36, height: 36, borderRadius: 10, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' },
  boxOn: { backgroundColor: colors.successBg },
  category: { flex: 1, fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '700', color: colors.primary },
  categoryImportant: { color: colors.caution },
  text: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '500', color: colors.text },
  keyword: { fontWeight: '800', color: colors.caution },
  textDone: { color: colors.textSub },
  condition: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, fontWeight: '600', color: colors.text },
});
