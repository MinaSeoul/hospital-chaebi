import { Pressable, StyleSheet, View } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { InfoBox } from '../../components/Blocks';
import { Icon } from '../../components/Icon';
import { colors, minTouchSize, radius, spacing, typo } from '../../theme';
import type { VisitPlan } from '../../types/visitPlan';
import { Checklist } from './Checklist';
import { usePlainGuides } from './usePlainGuides';
import type { InstructionView } from './viewModel';
import { isChecklistTask } from './instructionAttention';

export function PlainInstructions({
  plan,
  items,
  isDone,
  onToggle,
  onReview,
  sourcePlanId,
  commonItems = [],
}: {
  plan: VisitPlan | null | undefined;
  items: InstructionView[];
  isDone: (id: string) => boolean;
  onToggle: (id: string) => void;
  onReview?: () => void;
  sourcePlanId?: string;
  /** 안내문 전체에 해당하는 공통 안내(병원 이용 안내 등). 참고 안내에 함께 보여 준다. */
  commonItems?: InstructionView[];
}) {
  const plain = usePlainGuides(plan, items.filter(isChecklistTask).map((i) => i.id));
  const easyOn = plain.status === 'on' || plain.status === 'loading';

  if (items.length === 0) {
    return <View style={styles.wrap}>
      <InfoBox tone="neutral" icon="checklist" title="이 일정에 연결된 준비사항이 없어요" />
      {commonItems.length ? <Checklist items={[]} isDone={isDone} onToggle={onToggle} grouped referenceItems={commonItems}
        onReview={onReview} sourcePlanId={sourcePlanId} /> : null}
    </View>;
  }

  return (
    <View style={styles.wrap}>
      {plain.available ? (
        <View style={styles.switch} accessibilityRole="tablist">
          <ModeTab label="원문" selected={!easyOn} onPress={plain.showOriginal} />
          <ModeTab label={plain.status === 'loading' ? '바꾸는 중…' : '쉬운 말'} icon="auto-fix-high"
            selected={easyOn} disabled={plain.status === 'loading'} onPress={plain.showEasy} />
        </View>
      ) : null}
      {plain.status === 'loading' ? (
        <Text style={styles.note}>쉬운 말로 바꾸는 중이에요. 원문을 누르면 바로 원문으로 돌아가요.</Text>
      ) : null}
      {plain.status === 'on' ? (
        <Text style={styles.note}>쉬운 말로 바꿨어요. 원문과 함께 확인해 주세요.</Text>
      ) : null}
      {plain.status === 'error' ? (
        <InfoBox tone="neutral" icon="info-outline" title="지금은 쉬운 말로 바꿀 수 없어요"
          message="원문을 그대로 보여 드려요. 잠시 후 다시 눌러 주세요." />
      ) : null}
      <Checklist items={items} isDone={isDone} onToggle={onToggle} plain={plain.guides} grouped
        onReview={onReview} sourcePlanId={sourcePlanId} referenceItems={commonItems} />
    </View>
  );
}

function ModeTab({ label, icon, selected, disabled, onPress }: {
  label: string;
  icon?: 'auto-fix-high';
  selected: boolean;
  disabled?: boolean;
  onPress: () => void;
}) {
  return (
    <Pressable accessibilityRole="tab" accessibilityState={{ selected, disabled }} disabled={disabled}
      onPress={onPress} style={[styles.tab, selected && styles.tabOn]}>
      {icon ? <Icon name={icon} size={22} color={selected ? colors.onPrimary : colors.primary} /> : null}
      <Text style={[styles.tabText, selected && styles.tabTextOn]}>{label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.md },
  switch: { flexDirection: 'row', padding: 4, gap: 4, borderRadius: radius.button, backgroundColor: colors.surface },
  tab: {
    flex: 1, minHeight: minTouchSize, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 4,
    borderRadius: radius.button - 4,
  },
  tabOn: { backgroundColor: colors.primary },
  tabText: { fontSize: typo.heading.fontSize, lineHeight: typo.heading.lineHeight, fontWeight: '700', color: colors.primary },
  tabTextOn: { color: colors.onPrimary },
  note: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, color: colors.textSub, paddingHorizontal: 4 },
});
