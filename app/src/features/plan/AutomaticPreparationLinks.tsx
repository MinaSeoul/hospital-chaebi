import { tidyText } from './tidyText';
import { useState } from 'react';
import { router } from 'expo-router';
import { Pressable, ScrollView, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';
import { BottomSheet, InfoBox, SectionHeader } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { colors, radius, spacing, typo } from '../../theme';
import { chooseInstructionTarget, chooseInstructionTargets } from './preparationLinkStore';
import { comparisonCandidates, excludedInstruction, linkReason, linkTargets, originalLink, validLink, validTargets } from './preparationLinks';
import { useAutomaticPreparationLinks } from './useAutomaticPreparationLinks';
import { stripListMarks } from './tidyText';
import type { PlanView } from './viewModel';
import { todayKey } from '../schedule/dateUtils';
import { linkGuide, useScheduleStore } from '../schedule/scheduleStore';
import { SourceEvidence } from './SourceEvidence';
import { InstructionContentReview } from './InstructionContentReview';

export function AutomaticPreparationLinks({ view }: { view: PlanView | null }) {
  const { status, candidates, links, result, retry, canRetry, incomplete } = useAutomaticPreparationLinks(view);
  const schedules = useScheduleStore();
  const [selecting, setSelecting] = useState<string | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [showConnected, setShowConnected] = useState(false);
  const [showExcluded, setShowExcluded] = useState(false);
  if (!view?.linkableInstructions.length) return null;
  const active = view.linkableInstructions.find(i => i.id === selecting);
  const legacy = candidates.find(c => c.key === schedules.guideLinks[view.planId]);
  const effectiveLink = (id: string) => {
    const item = view.linkableInstructions.find(i => i.id === id)!;
    return legacy && !item.originalTargetKeys?.length
      ? { targets: [{ key: legacy.key, revision: legacy.revision }], mode: 'manual' as const }
      : links[id] ?? originalLink(item, candidates);
  };
  const connected = view.linkableInstructions.filter(i => validLink(effectiveLink(i.id), candidates));
  const excluded = view.linkableInstructions.filter(i => excludedInstruction(links[i.id], candidates));
  const targets = [...new Set(connected.flatMap(i => validTargets(effectiveLink(i.id), candidates).map(t => t.key)))];
  async function choose(keys: string[]) {
    if (!view || !active) return;
    if (legacy) {
      for (const item of view.linkableInstructions.filter(i => !i.originalTargetKeys?.length))
        await chooseInstructionTarget(view.planId, item.id, legacy);
      linkGuide(view.planId, null);
    }
    await chooseInstructionTargets(view.planId, active.id, candidates.filter(c => keys.includes(c.key)));
    setSelecting(null);
  }
  const decision = result?.decisions.find(d => d.instruction_id === selecting);
  const options = comparisonCandidates(candidates, view, todayKey())
    .sort((a, b) => Number(decision?.candidate_keys.includes(b.key)) - Number(decision?.candidate_keys.includes(a.key)));
  return <View style={{ gap: spacing.sm }}>
    <SectionHeader title="준비 안내와 일정 연결" />
    {status === 'loading' ? <InfoBox tone="info" icon="schedule" message="병원 일정과 안내를 비교하고 있어요. 다른 내용은 먼저 볼 수 있어요." /> : null}
    {status === 'error' ? <>
      <InfoBox tone="info" icon="info-outline" message={incomplete
        ? '일부 일정을 불러오지 못해 자동 연결을 기다리고 있어요. 안내는 보관되어 있어요.'
        : '지금은 자동 비교를 하지 못했어요. 잠시 후 다시 시도하거나 일정을 직접 고를 수 있어요.'} />
      <Button variant="secondary" label={incomplete ? '일정 다시 불러오기' : '자동 연결 다시 시도'}
        disabled={!canRetry} onPress={() => void retry()} />
    </> : null}
    {status === 'idle' && !candidates.length ? <InfoBox tone="info" icon="event-note"
      message="예약 일정이 생기면 이 안내와 자동으로 연결해 드려요. 예약이 적힌 안내문을 함께 올려 주세요." /> : null}
    {connected.length ? <>
      <InfoBox tone="info" icon="check-circle-outline" message={`준비 안내 ${connected.length}개를 일정에 연결했어요. 해당 일정의 준비사항에서 볼 수 있어요.`} />
      {targets.map(key => {
        const target = candidates.find(c => c.key === key)!;
        return <Button key={key} variant="secondary" label={`${target.date ?? '날짜 미정'} ${target.title} 보기`} onPress={() => {
          const parts = target.key.split(':');
          if (parts[0] === 'd') router.push(`/result/${parts[1]}/event/${parts.slice(2).join(':')}`);
          if (parts[0] === 'm') router.push(`/schedule/${parts.slice(1).join(':')}`);
        }} />;
      })}
      <Button variant="link" label={showConnected ? '연결된 안내 접기' : '연결된 안내 확인·변경'} onPress={() => setShowConnected(!showConnected)} />
    </> : null}
    {excluded.length ? <>
      <Button variant="link" label={showExcluded ? '접기' : `이번 일정에 해당하지 않는 안내 ${excluded.length}개 보기`}
        onPress={() => setShowExcluded(!showExcluded)} />
      {showExcluded ? excluded.map(item => <View key={item.id} style={{ gap: spacing.xs }}>
        <Text style={typo.body}>{item.text}</Text>
        <SourceEvidence planId={view.planId} collapsed evidence={item.evidence} />
      </View>) : null}
    </> : null}
    {view.linkableInstructions.filter(item => !excludedInstruction(links[item.id], candidates) &&
      (showConnected || !validLink(effectiveLink(item.id), candidates) ||
      (item.review.kind === 'content' && item.review.needsReview))).map(item => {
      const link = effectiveLink(item.id);
      const connected = validLink(link, candidates);
      const linkedTargets = candidates.filter(c => validTargets(link, candidates).some(t => t.key === c.key));
      const suggestion = result?.decisions.find(d => d.instruction_id === item.id);
      return <View key={item.id} style={{ gap: spacing.xs, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.card }}>
        <Text style={typo.body}>{stripListMarks(item.text)}</Text>
        {item.condition ? <Text style={typo.body}>해당하는 경우: {item.condition}</Text> : null}
        {item.review.kind === 'content' && item.review.needsReview ? <InfoBox tone="caution" icon="info-outline"
          message={item.contentReview?.message ?? item.review.message ?? '안내 내용을 원문에서 확인해 주세요.'} /> : null}
        <Text style={{ ...typo.body, color: colors.textSub }}>{linkedTargets.length
          ? `${link?.mode === 'automatic' ? '자동 연결' : '연결됨'} · ${linkedTargets.map(t => `${t.date ?? ''} ${t.title}`).join(' / ')}`
          : link?.mode === 'manual' ? '아직 일정을 고르지 않았어요. 나중에 이어서 연결할 수 있어요.'
            : status === 'loading' ? '일정을 비교하고 있어요.'
              : status === 'error' ? '자동 연결을 마치면 해당 일정에서 볼 수 있어요.'
                : !candidates.length ? '예약을 추가하면 자동으로 연결해 드려요.' : linkReason(suggestion?.reason ?? '')}</Text>
        {!connected && linkedTargets.length ? <Text style={typo.body}>변경되거나 삭제된 일정의 연결을 다시 확인해 주세요.</Text> : null}
        {status === 'idle' && candidates.length > 0 ? <Button variant="secondary" label={linkedTargets.length ? '연결 바꾸기' : '일정 고르기'} onPress={() => {
          setSelected(linkTargets(link).map(t => t.key)); setSelecting(item.id);
        }} /> : null}
        <SourceEvidence planId={view.planId} collapsed evidence={item.evidence} />
        <InstructionContentReview planId={view.planId} item={item} />
      </View>;
    })}
    <BottomSheet visible={!!active} onClose={() => setSelecting(null)} icon="event" title="어느 일정에 필요한 안내인가요?" message={active ? stripListMarks(active.text) : ''}>
      <Text style={typo.body}>공통 안내는 해당하는 일정을 여러 개 고를 수 있어요.</Text>
      {!options.length ? <InfoBox tone="info" icon="event-busy"
        message="연결할 예약 일정이 없어요. 알고 있는 예약을 먼저 추가해 주세요." /> : null}
      <ScrollView style={{ maxHeight: 320 }} contentContainerStyle={{ gap: spacing.sm }}>
        {options.map(c => <Pressable key={c.key} accessibilityRole="checkbox" accessibilityState={{ checked: selected.includes(c.key) }}
          style={{ minHeight: 56, padding: spacing.md, borderRadius: radius.card,
            backgroundColor: selected.includes(c.key) ? colors.surface : colors.card,
            borderWidth: 2, borderColor: selected.includes(c.key) ? colors.primary : colors.border }}
          onPress={() => setSelected(keys => keys.includes(c.key) ? keys.filter(k => k !== c.key) : [...keys, c.key])}>
          <Text style={typo.body}>{selected.includes(c.key) ? '✓ 선택됨 · ' : ''}{`${c.date ?? '날짜 미정'} ${c.time ?? ''} ${c.title}${c.hospital ? ` · ${c.hospital}` : ''}`}</Text>
        </Pressable>)}
      </ScrollView>
      <Button label={`선택한 ${selected.filter(k => options.some(c => c.key === k)).length}개 일정에 연결`} disabled={!selected.some(k => options.some(c => c.key === k))}
        onPress={() => void choose(selected.filter(k => options.some(c => c.key === k)))} />
      <Button variant="link" label={active && linkTargets(effectiveLink(active.id)).length ? '연결 풀기' : '나중에 연결하기'}
        onPress={() => void choose([])} />
    </BottomSheet>
  </View>;
}
