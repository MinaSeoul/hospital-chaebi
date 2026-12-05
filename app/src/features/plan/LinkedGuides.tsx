import { router } from 'expo-router';
import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { AppText as Text } from '../../components/AppText';
import { BottomSheet, InfoBox, SectionHeader } from '../../components/Blocks';
import { Button } from '../../components/Button';
import { Icon } from '../../components/Icon';
import { useScheduleStore, linkGuide } from '../schedule/scheduleStore';
import { useChecklist } from '../checklist/checklistStore';
import { SourceEvidence } from './SourceEvidence';
import { Checklist } from './Checklist';
import { usePlanView } from './usePlanView';
import { useLinkedPreparationGroups } from '../share/useLinkedInstructions';
import { unlinkInstructionTarget } from './preparationLinkStore';
import type { InstructionView } from './viewModel';
import { colors, radius, shadow, spacing, typo } from '../../theme';

/** 일정에 연결한 준비 안내문 (시안 ui_10_4): 준비사항 체크리스트 + ‘연결된 안내문’ 카드와 연결 풀기 */
function Guide({ id, instructions, automatic, scheduleKey }: { id: string; instructions: InstructionView[]; automatic: boolean; scheduleKey: string }) {
  const [confirming, setConfirming] = useState(false);
  const { view } = usePlanView(id);
  const { isDone, toggleDone } = useChecklist(id, scheduleKey);
  // AI가 정한 안내문 제목(‘갑상선 수술 후 주의사항’)을 준비사항 제목으로 쓴다. 예전 결과처럼 제목이 없으면 기존 이름을 쓴다.
  const name = view?.title ?? (view?.hospital ? `${view.hospital} 준비 안내` : '준비 안내');
  const count = instructions.length;
  return <>
    {view && count > 0 ? <Checklist title={view?.title ?? '연결한 안내문의 준비사항'} items={instructions} isDone={isDone} onToggle={toggleDone} sourcePlanId={id} /> : null}
    {view && instructions.some(item => item.review.needsReview || item.referenceTitle) ? <SourceEvidence planId={id} evidence={instructions.flatMap(item => item.evidence)} /> : null}
    <SectionHeader title="연결된 안내문" right="1장" />
    <View style={styles.card}>
      <View style={styles.icon}><Icon name="description" size={28} /></View>
      <View style={styles.body}>
        <Text style={styles.title}>{name}</Text>
        <Text style={styles.sub}>준비사항 {count}개 · {automatic ? '자동 연결' : '내가 연결함'}</Text>
      </View>
      <Pressable accessibilityRole="button" accessibilityLabel={`${name} 연결 풀기`} onPress={() => setConfirming(true)}
        hitSlop={8} style={styles.unlink}>
        <Text style={styles.unlinkText}>연결 풀기</Text>
      </Pressable>
    </View>
    <BottomSheet visible={confirming} onClose={() => setConfirming(false)} icon="link-off"
      title="이 일정에서 연결을 풀까요?" message="준비사항이 이 일정에서 빠져요. 안내문은 보관함에 남아요.">
      <Button label="연결 풀기" size="large" variant="danger" onPress={() => {
        setConfirming(false); linkGuide(id, null);
        instructions.forEach(item => void unlinkInstructionTarget(id, item.id, scheduleKey));
      }} />
      <Button label="그대로 두기" size="large" variant="secondary" onPress={() => setConfirming(false)} />
    </BottomSheet>
  </>;
}

export function LinkedGuides({ scheduleKey }: { scheduleKey: string }) {
  const { mergedEvents } = useScheduleStore();
  const { groups, loading, incomplete, canRetry, retry } = useLinkedPreparationGroups(scheduleKey);
  return <>
    {loading ? <InfoBox tone="info" message="연결한 안내문을 불러오고 있어요." /> : incomplete ? <>
      <InfoBox tone="caution" message="일부 준비 안내를 불러오지 못했어요. 아래 내용이 전부가 아닐 수 있어요." />
      {canRetry ? <Button label="준비 안내 다시 불러오기" variant="secondary" onPress={() => void retry()} /> : <>
        <Text style={typo.body}>보관함에서 안내문 상태를 확인해 주세요. 원본 안내문을 다시 올릴 수도 있어요.</Text>
        <Button label="보관함에서 확인하기" variant="secondary" onPress={() => router.push('/archive')} />
      </>}
    </> : null}
    {mergedEvents.filter(m => m.targetKey === scheduleKey).map(m => <Button key={m.planId + m.eventId}
      label="합친 안내문의 일정·준비사항 보기" icon="merge-type" variant="secondary"
      onPress={() => router.push(`/result/${m.planId}/event/${m.eventId}`)} />)}
    {groups.map(group => <Guide key={group.planId} id={group.planId} instructions={group.instructions} automatic={group.automatic} scheduleKey={scheduleKey} />)}</>;
}

const styles = StyleSheet.create({
  card: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, padding: spacing.md, borderRadius: radius.card, backgroundColor: colors.card, ...shadow.card },
  icon: { width: 52, height: 52, borderRadius: 14, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center' },
  body: { flex: 1, gap: 2 },
  title: { fontSize: typo.body.fontSize, lineHeight: typo.body.lineHeight, fontWeight: '700', color: colors.text },
  sub: { fontSize: typo.small.fontSize, lineHeight: typo.small.lineHeight, color: colors.textSub },
  unlink: { minHeight: 48, justifyContent: 'center', paddingHorizontal: 4 },
  unlinkText: { fontSize: typo.body.fontSize, fontWeight: '700', color: colors.caution, textDecorationLine: 'underline' },
});
