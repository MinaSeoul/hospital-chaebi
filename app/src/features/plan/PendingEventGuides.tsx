import { useState } from 'react';
import { router } from 'expo-router';
import { StyleSheet, View } from 'react-native';

import { AppText as Text } from '../../components/AppText';
import { InfoBox, SectionHeader } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { cardPadding, colors, radius, spacing, typo } from '../../theme';
import { useScheduleStore } from '../schedule/scheduleStore';
import { ConditionLine } from './ConditionLine';
import { CategoryLabel, EmojiMark } from './CategoryLabel';
import { useGuideGroups } from './useGuideLayout';
import { instructionPresentation } from './conditionText';
import { chooseInstructionTargets } from './preparationLinkStore';
import { linkSuggestions, pendingPreparationInstructions } from './preparationLinks';
import { useAutomaticPreparationLinks } from './useAutomaticPreparationLinks';
import type { PlanView } from './viewModel';

/**
 * 일정 상세에서, 아직 어느 검사의 안내인지 정해지지 않은 준비 안내를 ‘참고 안내’처럼 읽기 좋게 보여 주고
 * 이 일정에 필요한 안내라면 그 자리에서 연결한다. 연결한 안내는 이 일정의 준비사항으로 옮겨 가고, 이 목록에서는 사라진다.
 */
export function PendingEventGuides({ view, eventId }: { view: PlanView; eventId: string }) {
  const { candidates, links, status, result } = useAutomaticPreparationLinks(view);
  const schedules = useScheduleStore();
  const [busy, setBusy] = useState<string | null>(null);
  const target = candidates.find(item => item.key === `d:${view.planId}:${eventId}`);
  const legacy = candidates.find(item => item.key === schedules.guideLinks[view.planId])?.key;
  const pending = pendingPreparationInstructions(view, links, candidates, legacy);
  const elsewhere = new Set(pending.filter(item => {
    if (status !== 'idle' || links[item.id]?.mode === 'manual') return false;
    const decision = result?.decisions.find(d => d.instruction_id === item.id);
    if (decision?.status !== 'confirm') return false;
    const { recommended } = linkSuggestions(decision, candidates);
    return recommended.length > 0 && !recommended.some(c => c.key === target?.key);
  }).map(item => item.id));
  const forThisEvent = pending.filter(item => !elsewhere.has(item.id));
  const groups = useGuideGroups(forThisEvent);
  if (!target || !pending.length) return null;

  const connect = async (id: string) => {
    if (busy) return;
    setBusy(id);
    try { await chooseInstructionTargets(view.planId, id, [target]); } finally { setBusy(null); }
  };

  return (
    <View style={styles.wrap}>
      {elsewhere.size > 0 ? <>
        <InfoBox tone="info" icon="link" message="다른 일정에 맞는 준비 안내가 있어요. 연결할 일정을 확인해 주세요." />
        <Button label="준비 안내 연결하기" variant="secondary"
          onPress={() => router.push({ pathname: '/guide-link', params: { planId: view.planId } })} />
      </> : null}
      {forThisEvent.length > 0 ? <>
      <SectionHeader title="연결할 준비 안내" right={`${forThisEvent.length}가지`}
        sub={status === 'loading' ? '병원 일정과 맞춰 보고 있어요' : '어느 검사 안내인지 정하지 못했어요. 이 일정에 필요한 안내만 연결해 주세요'} />
      <View style={styles.card}>
        {groups.map((group, groupIndex) => (
          <View key={group.key} style={[styles.row, groupIndex > 0 && styles.line]}>
            <CategoryLabel mark={group} label={group.title} style={styles.category} />
            {/* 연결은 안내 단위로 하므로 여기서는 자르지 않고 첫 조각 자리에 안내를 통째로 보여 준다. */}
            {group.items.filter(({ part }) => !part || part.index === 0).map(({ item, mark }) => {
              const presentation = instructionPresentation(item.text, item.condition);
              return (
                <View key={item.id} style={styles.entry}>
                  {mark ? <EmojiMark mark={mark} size={20} /> : null}
                  <View style={styles.entryBody}>
                    {presentation.condition ? <ConditionLine condition={presentation.condition} /> : null}
                    <Text style={styles.text}>{presentation.text}</Text>
                    <Button label="이 일정에 연결하기" icon="link" variant="outline" disabled={busy !== null}
                      onPress={() => void connect(item.id)} />
                  </View>
                </View>
              );
            })}
          </View>
        ))}
      </View>
      </> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.sm },
  card: { borderRadius: radius.card, backgroundColor: colors.card, overflow: 'hidden' },
  entry: { flexDirection: 'row', alignItems: 'flex-start', gap: spacing.xs, marginTop: spacing.xs },
  entryBody: { flex: 1, gap: spacing.xs },
  row: { gap: 6, padding: cardPadding },
  line: { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border },
  category: { ...typo.small, fontWeight: '700', color: colors.primary },
  text: { ...typo.body, color: colors.text },
});
