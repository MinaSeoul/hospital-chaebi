import { useCallback, useEffect, useMemo, useState, useSyncExternalStore } from 'react';
import { AppState } from 'react-native';
import type { VisitPlan } from '../../types/visitPlan';
import { RetryCache } from '../../utils/retryCache';
import { loadPlan, useDateEdits } from '../plan/planStore';
import { useScheduleStore } from '../schedule/scheduleStore';
import { useSchedules } from '../schedule/useSchedules';
import { usePreparationLinks } from '../plan/preparationLinkStore';
import { candidateReadiness } from '../plan/candidateReadiness';
import { linkedPlanIds, linkedPreparationGroups } from './linkedPreparations';

const cache = new RetryCache<VisitPlan>(loadPlan);

export function useLinkedPreparationGroups(scheduleKey: string) {
  const schedules = useScheduleStore();
  const preparation = usePreparationLinks();
  const { items, loading: schedulesLoading, retry: retrySchedules } = useSchedules();
  const edits = useDateEdits();
  const version = useSyncExternalStore(cache.subscribe, cache.snapshot, cache.snapshot);
  const [, wake] = useState(0);
  const idsKey = linkedPlanIds(scheduleKey, schedules.guideLinks, preparation.links).join('\n');
  const ids = idsKey ? idsKey.split('\n') : [];
  const retry = useCallback(async () => {
    await Promise.all([retrySchedules(true), ...idsKey.split('\n').filter(Boolean).map(id => cache.ensure(id, true))]);
    wake(n => n + 1);
  }, [idsKey, retrySchedules]);
  useEffect(() => {
    const resume = () => {
      if (AppState.currentState !== 'active') return;
      idsKey.split('\n').filter(Boolean).forEach(id => void cache.ensure(id));
      wake(n => n + 1);
    };
    idsKey.split('\n').filter(Boolean).forEach(id => void cache.ensure(id));
    const subscription = AppState.addEventListener('change', resume);
    const timer = setInterval(resume, 30_000);
    return () => { subscription.remove(); clearInterval(timer); };
  }, [idsKey]);
  const groups = useMemo(() => linkedPreparationGroups(scheduleKey,
    idsKey.split('\n').flatMap(id => { const plan = cache.values.get(id); return plan && plan !== 'error' ? [plan] : []; }),
    edits, schedules.guideLinks, preparation.links, items.flatMap(i => i.linkCandidate ? [i.linkCandidate] : [])),
  // eslint-disable-next-line react-hooks/exhaustive-deps
  [scheduleKey, idsKey, version, edits, schedules.guideLinks, preparation.links, items]);
  const ready = candidateReadiness(ids, cache.values);
  const targetMissing = ids.length > 0 && !items.some(item => item.key === scheduleKey);
  const loading = !schedules.hydrated || !preparation.hydrated || ready.loading ||
    ids.some(id => cache.inflight.has(id)) || (targetMissing && schedulesLoading);
  const incomplete = ready.incomplete || (targetMissing && !schedulesLoading);
  const canRetry = ids.some(id => cache.failures.get(id)?.retryable) || targetMissing;
  const instructions = useMemo(() => groups.flatMap(group => group.instructions), [groups]);
  return { groups, instructions, loading, incomplete, canRetry, retry };
}

export const useLinkedInstructions = useLinkedPreparationGroups;
