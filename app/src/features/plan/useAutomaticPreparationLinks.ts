import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { AppState, Platform } from 'react-native';
import { RetryCache } from '../../utils/retryCache';
import { API_MOCK_MODE, comparePreparationLinks } from '../../api/plans';
import { todayKey } from '../schedule/dateUtils';
import { useScheduleStore } from '../schedule/scheduleStore';
import { useSchedules } from '../schedule/useSchedules';
import { acceptLinkResult, usePreparationLinks } from './preparationLinkStore';
import { comparisonCandidates, eventCandidates, type LinkResult } from './preparationLinks';
import type { PlanView } from './viewModel';

const comparisons = new RetryCache<LinkResult>(snapshot => {
  const { planId, candidates, today, excluded } = JSON.parse(snapshot);
  return comparePreparationLinks(planId, candidates, today, excluded);
});

export function useAutomaticPreparationLinks(view: PlanView | null) {
  const { items, hydrated, loading, incomplete, recoverable, retry: reloadSchedules } = useSchedules();
  useSyncExternalStore(comparisons.subscribe, comparisons.snapshot, comparisons.snapshot);
  const [wake, setWake] = useState(0);
  const store = usePreparationLinks();
  const schedules = useScheduleStore();
  const [status, setStatus] = useState<'idle' | 'loading' | 'error'>('idle');
  const today = todayKey();
  const candidates = [...new Map([
    ...(view ? eventCandidates(view) : []),
    ...items.flatMap(item => item.linkCandidate ? [item.linkCandidate] : []),
  ].map(item => [item.key, item])).values()].sort((a, b) => a.key.localeCompare(b.key));
  const planId = view?.planId ?? '';
  const excluded = view && schedules.selections[planId] ? view.events.filter(e =>
    !schedules.selections[planId].includes(e.id) || schedules.mergedEvents.some(m => m.planId === planId && m.eventId === e.id))
    .map(e => `d:${planId}:${e.id}`) : [];
  const requestCandidates = comparisonCandidates(candidates, view, today);
  const visibleCandidates = candidates.filter(c => !excluded.includes(c.key));
  const snapshot = JSON.stringify({ policy: 'preparation-links-8', planId, candidates: requestCandidates, today, excluded,
    instructions: view?.linkableInstructions.map(i => [i.id, i.text, i.condition, i.originalTargetKeys]) });
  const latest = useRef(snapshot);
  latest.current = snapshot;

  const remaining = view?.linkableInstructions.some(i => store.links[planId]?.[i.id]?.mode !== 'manual');
  useEffect(() => {
    if (!planId || !remaining || API_MOCK_MODE || schedules.guideLinks[planId]) { setStatus('idle'); return; }
    if (!hydrated || loading || !store.hydrated) { setStatus('loading'); return; }
    if (incomplete) { setStatus('error'); return; }
    if (requestCandidates.length > 200) { setStatus('error'); return; }
    if (store.results[planId]?.request === snapshot) { setStatus('idle'); return; }
    setStatus('loading');
    let cancelled = false;
    comparisons.ensure(snapshot).then(async () => {
      if (cancelled || latest.current !== snapshot) return;
      const result = comparisons.values.get(snapshot);
      if (!result || result === 'error') { setStatus('error'); return; }
      if (result.plan_id !== planId) { setStatus('error'); return; }
      await acceptLinkResult(snapshot, result, visibleCandidates);
      if (!cancelled && latest.current === snapshot) setStatus('idle');
    }).catch(() => { if (!cancelled && latest.current === snapshot) setStatus('error'); });
    return () => { cancelled = true; };
    // snapshot identifies the complete comparison input; link changes don't restart a request.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [snapshot, hydrated, loading, incomplete, store.hydrated, planId, !!schedules.guideLinks[planId], wake]);
  useEffect(() => {
    const resume = () => { if (AppState.currentState === 'active') setWake(value => value + 1); };
    const subscription = AppState.addEventListener('change', resume);
    const timer = setInterval(resume, 30_000);
    if (Platform.OS === 'web' && typeof window !== 'undefined') window.addEventListener('online', resume);
    return () => {
      subscription.remove(); clearInterval(timer);
      if (Platform.OS === 'web' && typeof window !== 'undefined') window.removeEventListener('online', resume);
    };
  }, []);
  const retry = useCallback(async () => {
    if (incomplete) await reloadSchedules(true);
    else await comparisons.ensure(snapshot, true);
    setWake(value => value + 1);
  }, [incomplete, reloadSchedules, snapshot]);
  const failure = comparisons.failures.get(snapshot);
  const canRetry = (incomplete && recoverable) || (!!failure?.retryable && Date.now() >= failure.nextTry);
  const initialComparison = status === 'idle' && planId && remaining && !API_MOCK_MODE &&
    !schedules.guideLinks[planId] && store.results[planId]?.request !== snapshot;
  return { status: initialComparison || comparisons.inflight.has(snapshot) ? 'loading' as const : status, retry, canRetry, incomplete, candidates: visibleCandidates, links: store.links[planId] ?? {},
    result: store.results[planId]?.request === snapshot ? store.results[planId].result : null };
}
