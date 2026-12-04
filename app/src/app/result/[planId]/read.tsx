import { useLocalSearchParams } from 'expo-router';
import { PlanLoadState } from '../../../features/plan/PlanLoadState';
import { PlanReader } from '../../../features/plan/PlanReader';
import { usePlanView } from '../../../features/plan/usePlanView';

import { useLinkedInstructions } from '../../../features/share/useLinkedInstructions';
import { useScheduleStore } from '../../../features/schedule/scheduleStore';

export default function ReadScreen() {
  const { planId, scope } = useLocalSearchParams<{ planId: string; scope?: string }>();
  const { status, view, errorMessage, retry } = usePlanView(planId);
  const { selections } = useScheduleStore();
  // 일정 상세에서 들어오면(scope=event:ID) 그 일정에 연결한 준비 안내도 함께 읽는다.
  const eventId = scope?.startsWith('event:') ? scope.slice('event:'.length) : null;
  const linked = useLinkedInstructions(eventId ? `d:${planId}:${eventId}` : '');
  if (!view) return <PlanLoadState status={status === 'error' ? 'error' : 'loading'} errorMessage={errorMessage} onRetry={retry} />;
  if (eventId && (linked.loading || linked.incomplete)) {
    return <PlanLoadState status={linked.loading ? 'loading' : 'error'} errorMessage="연결한 준비 안내를 불러오지 못했어요." onRetry={() => void linked.retry()} />;
  }
  const selected = selections[planId];
  const visible = selected && !eventId ? { ...view, events: view.events.filter(e => selected.includes(e.id)) } : view;
  return <PlanReader view={visible} scope={scope ?? 'all'} linked={eventId ? linked.instructions : undefined} />;
}
