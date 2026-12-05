import { useState } from 'react';
import { router } from 'expo-router';
import { Pressable, ScrollView, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';
import { BottomSheet, InfoBox, SectionHeader } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { colors, radius, spacing, typo } from '../../theme';
import { chooseInstructionTarget, chooseInstructionGroup } from './preparationLinkStore';
import { comparisonCandidates, preparationLinkQuestion, excludedInstruction, linkReason, linkSuggestions, linkTargets, originalLink,
  validLink, validTargets, type LinkCandidate } from './preparationLinks';
import { useAutomaticPreparationLinks } from './useAutomaticPreparationLinks';
import { stripListMarks } from './tidyText';
import type { PlanView } from './viewModel';
import { dateLabel, todayKey } from '../schedule/dateUtils';
import { linkGuide, useScheduleStore } from '../schedule/scheduleStore';
import { LINK_CATEGORY_LABEL } from './scheduleCategory';
import { SourceEvidence } from './SourceEvidence';
import { InstructionContentReview } from './InstructionContentReview';

/** 안내문 전체를 한 일정에 연결할지 물을 때 쓰는 표시값 */
const DOCUMENT = 'document';

function scheduleName(c: LinkCandidate) {
  return `${c.date ? dateLabel(c.date) ?? c.date : '날짜 미정'} ${c.title}`;
}

export function AutomaticPreparationLinks({ view, pendingOnly = false, questionOnly = false }: {
  view: PlanView | null; pendingOnly?: boolean; questionOnly?: boolean;
}) {
  const { status, candidates, links, result, retry, canRetry, incomplete } = useAutomaticPreparationLinks(view);
  const schedules = useScheduleStore();
  const [selecting, setSelecting] = useState<string | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [expanded, setExpanded] = useState(false);
  const [showConnected, setShowConnected] = useState(false);
  const [showExcluded, setShowExcluded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  if (!view?.linkableInstructions.length) return null;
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
  const options = comparisonCandidates(candidates, view, todayKey());
  const hasPending = view.linkableInstructions.some(i => !excludedInstruction(links[i.id], candidates) &&
    !validLink(effectiveLink(i.id), candidates));
  if ((pendingOnly || questionOnly) && !hasPending) return null;

  // 안내문 한 장에 한 번 묻는다: 아직 고르지 않은 안내들이 가장 많이 가리키는 일정
  const question = status === 'idle' ? preparationLinkQuestion(view, links, options, result, legacy?.key) : null;
  const asked = new Set(question?.instructionIds ?? []);

  // 시트에서 연결할 안내들과, 권하는 일정 단계
  const sheetIds = selecting === DOCUMENT ? question?.instructionIds ?? [] : selecting ? [selecting] : [];
  const active = view.linkableInstructions.find(i => i.id === sheetIds[0]);
  const decision = result?.decisions.find(d => d.instruction_id === sheetIds[0]);
  const suggestions = linkSuggestions(decision, options);
  // ‘아니요’라고 답한 일정은 권하는 목록에서 빼고 ‘다른 일정’으로 보낸다.
  const recommended = selecting === DOCUMENT ? suggestions.recommended.filter(c => c.key !== question?.target.key) : suggestions.recommended;
  const others = [...suggestions.others, ...suggestions.recommended.filter(c => !recommended.includes(c))];
  const listed = expanded ? [...recommended, ...others] : recommended;
  const kind = LINK_CATEGORY_LABEL[suggestions.category];

  function open(id: string, keys: string[]) {
    // 이미 연결한 일정을 바꿀 때는 그 일정이 보이도록 전체 목록으로 연다.
    setSelected(keys); setExpanded(keys.length > 0); setSelecting(id);
  }
  async function choose(ids: string[], keys: string[]) {
    if (!view || busy) return;
    setBusy(true); setError(false);
    try {
      if (legacy) {
        for (const item of view.linkableInstructions.filter(i => !i.originalTargetKeys?.length))
          await chooseInstructionTarget(view.planId, item.id, legacy);
        linkGuide(view.planId, null);
      }
      await chooseInstructionGroup(view.planId, ids, candidates.filter(c => keys.includes(c.key)));
      setSelecting(null);
    } catch { setError(true); }
    finally { setBusy(false); }
  }
  const chosen = selected.filter(k => listed.some(c => c.key === k));
  const guideName = question?.aftercare
    ? question.target.category === 'surgery' ? '수술 후 안내' : question.target.category === 'exam' ? '검사 후 안내' : '사후 관리 안내'
    : '준비 안내';

  return <View style={{ gap: spacing.sm }}>
    {!questionOnly ? <SectionHeader title="준비 안내와 일정 연결" /> : null}
    {error ? <InfoBox tone="caution" message="연결을 저장하지 못했어요. 다시 눌러 주세요." /> : null}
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
    {question ? <View style={{ gap: spacing.sm, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.surface,
      borderWidth: 2, borderColor: colors.primary }}>
      <Text accessibilityRole="header" style={{ ...typo.title, fontWeight: '700' }}>{`이 ${guideName}를 기존 ${scheduleName(question.target)} 일정에 연결할까요?`}</Text>
      <Text style={{ ...typo.body, color: colors.textSub }}>아래 안내를 이 일정에서 함께 볼 수 있어요.</Text>
      {view.linkableInstructions.filter(i => asked.has(i.id)).slice(0, 3).map(i =>
        <Text key={i.id} style={typo.body} numberOfLines={questionOnly ? 2 : undefined}>{`· ${stripListMarks(i.text)}`}</Text>)}
      {question.instructionIds.length > 3 ? <Text style={{ ...typo.body, color: colors.textSub }}>{`외 ${question.instructionIds.length - 3}개`}</Text> : null}
      <Button label={busy ? '연결하고 있어요' : '네, 맞아요'} disabled={busy} icon="check-circle" onPress={() => void choose(question.instructionIds, [question.target.key])} />
      <Button variant="outline" label="아니요, 다른 일정이에요" disabled={busy} onPress={() => open(DOCUMENT, [])} />
    </View> : null}
    {!pendingOnly && !questionOnly && connected.length ? <>
      <InfoBox tone="info" icon="check-circle-outline" message={`준비 안내 ${connected.length}개를 일정에 연결했어요. 해당 일정의 준비사항에서 볼 수 있어요.`} />
      {targets.map(key => {
        const target = candidates.find(c => c.key === key)!;
        return <Button key={key} variant="secondary" label={`${scheduleName(target)} 보기`} onPress={() => {
          const parts = target.key.split(':');
          if (parts[0] === 'd') router.push(`/result/${parts[1]}/event/${parts.slice(2).join(':')}`);
          if (parts[0] === 'm') router.push(`/schedule/${parts.slice(1).join(':')}`);
        }} />;
      })}
      <Button variant="link" label={showConnected ? '연결된 안내 접기' : '연결된 안내 확인·변경'} onPress={() => setShowConnected(!showConnected)} />
    </> : null}
    {!pendingOnly && !questionOnly && excluded.length ? <>
      <Button variant="link" label={showExcluded ? '접기' : `이번 일정에 해당하지 않는 안내 ${excluded.length}개 보기`}
        onPress={() => setShowExcluded(!showExcluded)} />
      {showExcluded ? excluded.map(item => <View key={item.id} style={{ gap: spacing.xs }}>
        <Text style={typo.body}>{item.text}</Text>
        <SourceEvidence planId={view.planId} collapsed evidence={item.evidence} />
      </View>) : null}
    </> : null}
    {!questionOnly && view.linkableInstructions.filter(item => !excludedInstruction(links[item.id], candidates) && !asked.has(item.id) &&
      (showConnected || !validLink(effectiveLink(item.id), candidates) ||
      (item.review.kind === 'content' && item.review.needsReview))).map(item => {
      const link = effectiveLink(item.id);
      const isConnected = validLink(link, candidates);
      const linkedTargets = candidates.filter(c => validTargets(link, candidates).some(t => t.key === c.key));
      const suggestion = result?.decisions.find(d => d.instruction_id === item.id);
      return <View key={item.id} style={{ gap: spacing.xs, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.card }}>
        <Text style={typo.body}>{stripListMarks(item.text)}</Text>
        {item.condition ? <Text style={typo.body}>해당하는 경우: {item.condition}</Text> : null}
        {item.review.kind === 'content' && item.review.needsReview ? <InfoBox tone="caution" icon="info-outline"
          message={item.contentReview?.message ?? item.review.message ?? '안내 내용을 원문에서 확인해 주세요.'} /> : null}
        <Text style={{ ...typo.body, color: colors.textSub }}>{linkedTargets.length
          ? `${link?.mode === 'automatic' ? '자동 연결' : '연결됨'} · ${linkedTargets.map(scheduleName).join(' / ')}`
          : link?.mode === 'manual' ? '아직 일정을 고르지 않았어요. 나중에 이어서 연결할 수 있어요.'
            : status === 'loading' ? '일정을 비교하고 있어요.'
              : status === 'error' ? '자동 연결을 마치면 해당 일정에서 볼 수 있어요.'
                : !candidates.length ? '예약을 추가하면 자동으로 연결해 드려요.' : linkReason(suggestion?.reason ?? '')}</Text>
        {!isConnected && linkedTargets.length ? <Text style={typo.body}>변경되거나 삭제된 일정의 연결을 다시 확인해 주세요.</Text> : null}
        {status === 'idle' && candidates.length > 0 ? <Button variant="secondary" label={linkedTargets.length ? '연결 바꾸기' : '일정 고르기'}
          onPress={() => open(item.id, linkTargets(link).map(t => t.key))} /> : null}
        <SourceEvidence planId={view.planId} collapsed evidence={item.evidence} />
        <InstructionContentReview planId={view.planId} item={item} />
      </View>;
    })}
    <BottomSheet visible={!!active} onClose={() => setSelecting(null)} icon="event" title="어느 일정에 필요한 안내인가요?"
      message={selecting === DOCUMENT ? `준비 안내 ${sheetIds.length}개를 연결할 일정을 골라 주세요.` : active ? stripListMarks(active.text) : ''}>
      {!expanded && !recommended.length ? <InfoBox tone="info" icon="event-busy"
        message={`이 안내에 맞는 ${kind ? `${kind} ` : ''}일정이 아직 없어요.`} /> : null}
      {!expanded && recommended.length ? <Text style={typo.body}>비슷한 일정이에요. 공통 안내는 여러 개 고를 수 있어요.</Text> : null}
      <ScrollView style={{ maxHeight: 320 }} contentContainerStyle={{ gap: spacing.sm }}>
        {listed.map((c, index) => <View key={c.key} style={{ gap: spacing.xs }}>
          {expanded && index === recommended.length ? <Text style={{ ...typo.body, color: colors.textSub }}>다른 일정</Text> : null}
          <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: selected.includes(c.key) }}
            style={{ minHeight: 56, padding: spacing.md, borderRadius: radius.card,
              backgroundColor: selected.includes(c.key) ? colors.surface : colors.card,
              borderWidth: 2, borderColor: selected.includes(c.key) ? colors.primary : colors.border }}
            onPress={() => setSelected(keys => keys.includes(c.key) ? keys.filter(k => k !== c.key) : [...keys, c.key])}>
            {index === 0 && recommended.length ? <Text style={{ ...typo.small, fontWeight: '700', color: colors.primary }}>가장 비슷해요</Text> : null}
            <Text style={typo.body}>{selected.includes(c.key) ? '✓ 선택됨 · ' : ''}{`${scheduleName(c)}${c.time ? ` ${c.time}` : ''}${c.hospital ? ` · ${c.hospital}` : ''}`}</Text>
          </Pressable>
        </View>)}
      </ScrollView>
      {!expanded && others.length ? <Button variant="outline" label={`다른 일정에서 찾기 (${others.length}개)`} onPress={() => setExpanded(true)} /> : null}
      {chosen.length ? <Button label={`선택한 ${chosen.length}개 일정에 연결`} disabled={busy} onPress={() => void choose(sheetIds, chosen)} /> : null}
      {!recommended.length ? <Button variant="secondary" label={kind ? `${kind} 일정 추가하기` : '일정 추가하기'} icon="add" onPress={() => {
        setSelecting(null);
        router.push({ pathname: '/add', params: { hospital: view.hospital ?? '', linkFrom: view.planId } });
      }} /> : null}
      <Button variant="link" label={active && linkTargets(effectiveLink(active.id)).length && selecting !== DOCUMENT ? '연결 풀기' : '나중에 연결하기'}
        disabled={busy} onPress={() => void choose(sheetIds, [])} />
    </BottomSheet>
  </View>;
}
