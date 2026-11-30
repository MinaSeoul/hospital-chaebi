import { Stack, useLocalSearchParams, useRouter } from 'expo-router';
import { Screen } from '../../../../components/Screen';
import { PageTitle } from '../../../../components/PageTitle';
import { InfoBox } from '../../../../components/Blocks';
import { Button } from '../../../../components/Button';
import { EventCard } from '../../../../features/plan/EventCard';
import { PlanLoadState } from '../../../../features/plan/PlanLoadState';
import { displayGroups } from '../../../../features/plan/eventDisplay';
import { usePlanView } from '../../../../features/plan/usePlanView';
import { useScheduleStore } from '../../../../features/schedule/scheduleStore';

export default function BloodTestGroupScreen() {
  const { planId, eventId } = useLocalSearchParams<{ planId: string; eventId: string }>();
  const router = useRouter();
  const { status, view, errorMessage, retry } = usePlanView(planId);
  const store = useScheduleStore();
  if (status !== 'ready' || !view || !store.hydrated) return <PlanLoadState
    status={status === 'error' ? 'error' : 'loading'} errorMessage={errorMessage} onRetry={retry} />;
  const events = view.events.filter(event => (!store.planIds.includes(planId) || !store.selections[planId]
    || store.selections[planId].includes(event.id))
    && !store.mergedEvents.some(item => item.planId === planId && item.eventId === event.id));
  const group = displayGroups(events).find(items => items.some(item => item.id === eventId));
  return <Screen>
    <Stack.Screen options={{ title: '검사별 안내' }} />
    <PageTitle title={group && group.length > 1 ? `채혈 검사 ${group.length}개` : '검사 안내'} />
    {group ? <>
      <InfoBox tone="neutral" icon="info-outline" message="검사별 금식·약 안내가 다를 수 있어요. 각 검사를 눌러 준비사항을 확인해 주세요." />
      {group.map(event => <EventCard key={event.id} planId={planId} event={event} hospital={view.hospital}
        onReview={() => router.push(`/result/${planId}/event/${event.id}/confirm`)}
        onPress={() => router.push(`/result/${planId}/event/${event.id}`)} />)}
    </> : <InfoBox tone="neutral" icon="info-outline" message="일정이 수정되거나 내 일정에서 빠졌어요." />}
    <Button label="안내문 전체 일정 보기" variant="outline" onPress={() => router.replace(`/result/${planId}`)} />
  </Screen>;
}
