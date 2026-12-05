import { useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { SectionHeader } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { cardPadding, colors, radius, spacing, typo } from '../../theme';
import { useScheduleStore } from '../schedule/scheduleStore';
import { ConditionLine } from './ConditionLine';
import { CategoryLabel } from './CategoryLabel';
import { instructionPresentation } from './conditionText';
import { chooseInstructionTargets } from './preparationLinkStore';
import { pendingPreparationInstructions } from './preparationLinks';
import { useAutomaticPreparationLinks } from './useAutomaticPreparationLinks';
import type { PlanView } from './viewModel';

/**
 * 일정 상세에서, 아직 어느 검사의 안내인지 정해지지 않은 준비 안내를 ‘참고 안내’처럼 읽기 좋게 보여 주고
 * 이 일정에 필요한 안내라면 그 자리에서 연결한다. 연결한 안내는 이 일정의 준비사항으로 옮겨 가고, 이 목록에서는 사라진다.
 */
export function PendingEventGuides({ view, eventId }: { view: PlanView; eventId: string }) {
  const { candidates, links, status } = useAutomaticPreparationLinks(view);
  const schedules = useScheduleStore();
  const [busy, setBusy] = useState<string | null>(null);
  const target = candidates.find(item => item.key === `d:${view.planId}:${eventId}`);
  const legacy = candidates.find(item => item.key === schedules.guideLinks[view.planId])?.key;
  const pending = pendingPreparationInstructions(view, links, candidates, legacy);
  if (!target || !pending.length) return null;

  const connect = async (id: string) => {
    if (busy) return;
    setBusy(id);
    try { await chooseInstructionTargets(view.planId, id, [target]); } finally { setBusy(null); }
  };

  return (
    <View style={styles.wrap}>
      <SectionHeader title="연결할 준비 안내" right={`${pending.length}가지`}
        sub={status === 'loading' ? '병원 일정과 맞춰 보고 있어요' : '어느 검사 안내인지 정하지 못했어요. 이 일정에 필요한 안내만 연결해 주세요'} />
      <View style={styles.card}>
        {pending.map((item, index) => {
          const presentation = instructionPresentation(item.text, item.condition);
          return (
            <View key={item.id} style={[styles.row, index > 0 && styles.line]}>
              <CategoryLabel category={item.category} label={item.categoryLabel} text={item.text} style={styles.category} />
              {presentation.condition ? <ConditionLine condition={presentation.condition} /> : null}
              <Text style={styles.text}>{presentation.text}</Text>
              <Button label="이 일정에 연결하기" icon="link" variant="outline" disabled={busy !== null}
                onPress={() => void connect(item.id)} />
            </View>
          );
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.sm },
  card: { borderRadius: radius.card, backgroundColor: colors.card, overflow: 'hidden' },
  row: { gap: 6, padding: cardPadding },
  line: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border },
  category: { ...typo.small, fontWeight: '700', color: colors.primary },
  text: { ...typo.body, color: colors.text },
});
