import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { AppText as Text } from '../components/AppText';
import { Button } from '../components/Button';
import { Screen } from '../components/Screen';
import { PageTitle } from '../components/PageTitle';
import { InstructionList } from '../features/plan/InstructionList';
import { usePlanView } from '../features/plan/usePlanView';
import { PlanLoadState } from '../features/plan/PlanLoadState';
import { todayKey } from '../features/schedule/dateUtils';
import { linkGuide } from '../features/schedule/scheduleStore';
import { useSchedules } from '../features/schedule/useSchedules';
import { openSchedule } from '../features/schedule/openSchedule';
import { typo } from '../theme';

export default function GuideLink() {
  const { planId } = useLocalSearchParams<{ planId: string }>();
  const { view, status, retry, errorMessage } = usePlanView(planId);
  const { items, loading, hydrated } = useSchedules();
  const [key, choose] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  if (!view) return <PlanLoadState status={status === 'error' ? 'error' : 'loading'} onRetry={retry} errorMessage={errorMessage} />;
  const candidates = items.filter(item => item.dateKey && item.dateKey >= todayKey())
    .sort((a, b) => Number(!!view.hospital && b.hospital === view.hospital) - Number(!!view.hospital && a.hospital === view.hospital));
  const selected = candidates.find(item => item.key === key);
  return <Screen>
    <Stack.Screen options={{ title: '안내문 연결' }} />
    <PageTitle title="어느 일정의 안내인가요?" subtitle={view.hospital ?? '준비사항을 함께 볼 일정을 골라 주세요.'} />
    <InstructionList items={view.unlinkedInstructions} />
    {candidates.map(item => <Button key={item.key} variant={item.key === key ? 'primary' : 'outline'}
      label={[`${item.key === key ? '✓ 선택됨 · ' : ''}${item.title}`, item.dateText, item.timeText, item.place].filter(Boolean).join(' · ')}
      onPress={() => { choose(item.key); setConfirming(false); }} />)}
    {!candidates.length && <Text style={typo.body}>{loading || !hydrated ? '일정을 불러오고 있어요' : '연결할 일정이 아직 없어요'}</Text>}
    {confirming && selected ? <>
      <Text accessibilityLiveRegion="polite" style={typo.heading}>{selected.dateText} {selected.title}에 준비사항 {view.unlinkedInstructions.length}개를 연결할까요?</Text>
      <Button label="이 일정에 연결하기" onPress={() => { linkGuide(planId, selected.key); openSchedule(selected); }} />
      <Button label="다시 고르기" variant="outline" onPress={() => setConfirming(false)} />
    </> : candidates.length > 0 && <Button label="선택한 일정에 연결하기" disabled={!selected}
      onPress={() => setConfirming(true)} />}
    <Button label="새 일정으로 등록하기" variant={candidates.length ? 'secondary' : 'primary'}
      onPress={() => router.push({ pathname: '/add', params: { guide: planId, hospital: view.hospital ?? '' } })} />
    <Button label="나중에 연결할게요" variant="outline" onPress={() => router.navigate('/archive')} />
  </Screen>;
}
