import { useLocalSearchParams } from 'expo-router';
import { PlanLoadState } from '../../../features/plan/PlanLoadState';
import { PlanReader } from '../../../features/plan/PlanReader';
import { usePlanView } from '../../../features/plan/usePlanView';

import { useScheduleStore } from '../../../features/schedule/scheduleStore';

export default function ReadScreen() {
  const { planId, scope } = useLocalSearchParams<{ planId: string; scope?: string }>();
  const { status, view, errorMessage, retry } = usePlanView(planId);
  const { selections } = useScheduleStore();
  if (!view) return <PlanLoadState status={status === 'error' ? 'error' : 'loading'} errorMessage={errorMessage} onRetry={retry} />;
  const selected = selections[planId];
  const visible = selected ? { ...view, events: view.events.filter(e => selected.includes(e.id)) } : view;
  return <PlanReader view={visible} scope={scope ?? 'all'} />;
}
