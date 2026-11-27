import { router } from 'expo-router';
import { useState } from 'react';
import { AppText as Text } from '../../components/AppText';
import { Button } from '../../components/Button';
import { Card } from '../../components/Card';
import { useScheduleStore, linkGuide } from '../schedule/scheduleStore';
import { useChecklist } from '../checklist/checklistStore';
import { InstructionList } from './InstructionList';
import { usePlanView } from './usePlanView';
import { typo } from '../../theme';

function Guide({ id }: { id: string }) {
  const [confirming, setConfirming] = useState(false);
  const { view } = usePlanView(id);
  const { isDone, toggleDone } = useChecklist(id);
  return <Card>
    <Text style={typo.heading}>연결된 안내문 · {view?.hospital ?? '준비 안내'}</Text>
    {view && <InstructionList items={view.unlinkedInstructions} isDone={isDone} onToggle={toggleDone} />}
    {confirming ? <>
      <Text style={typo.body}>이 일정에서 연결을 풀까요? 안내문은 보관함에 남아요.</Text>
      <Button label="이 일정에서 연결 풀기" onPress={() => linkGuide(id, null)} />
      <Button label="그대로 두기" variant="outline" onPress={() => setConfirming(false)} />
    </> : <Button label="연결 풀기" variant="outline" onPress={() => setConfirming(true)} />}
  </Card>;
}

export function LinkedGuides({ scheduleKey }: { scheduleKey: string }) {
  const { guideLinks, mergedEvents } = useScheduleStore();
  return <>
    {mergedEvents.filter(m => m.targetKey === scheduleKey).map(m => <Button key={m.planId + m.eventId}
      label="합친 안내문의 일정·준비사항 보기" variant="secondary"
      onPress={() => router.push(`/result/${m.planId}/event/${m.eventId}`)} />)}
    {Object.entries(guideLinks).filter(([, key]) => key === scheduleKey).map(([id]) => <Guide key={id} id={id} />)}</>;
}
