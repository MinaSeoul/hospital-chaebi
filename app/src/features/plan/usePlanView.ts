import { useCallback, useEffect, useMemo, useState } from 'react';

import { PlanApiError } from '../../api/plans';
import type { VisitPlan } from '../../types/visitPlan';
import { NO_PLAN_ID_MESSAGE, planErrorInfo } from './planErrors';
import { loadPlan, useContactEdits, useDateEdits } from './planStore';
import { toPlanView, type PlanView } from './viewModel';
import { usePreparationLinks } from './preparationLinkStore';
import { visibleEventCandidates, withPreparationLinkReviews } from './preparationLinks';
import { useSchedules } from '../schedule/useSchedules';
import { useScheduleStore } from '../schedule/scheduleStore';

type State =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; plan: VisitPlan };

/**
 * 분석 결과를 불러와 화면용 모델로 돌려준다. 오류 문구는 쉬운 한국어로 바꾼다.
 * 기기에 보관된 결과가 있으면 그것을 쓰고, 사용자가 수정한 날짜·시간·장소를 반영한다.
 */
export function usePlanView(planId: string | undefined) {
  const [state, setState] = useState<State>({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);
  const edits = useDateEdits();
  const contactEdits = useContactEdits(planId);
  const preparationLinks = usePreparationLinks();
  const { items } = useSchedules();
  const schedules = useScheduleStore();

  useEffect(() => {
    if (!planId) {
      setState({ status: 'error', message: NO_PLAN_ID_MESSAGE });
      return;
    }
    let cancelled = false;
    setState({ status: 'loading' });
    loadPlan(planId)
      .then((plan) => !cancelled && setState({ status: 'ready', plan }))
      .catch((e: unknown) => {
        if (cancelled) return;
        const info = planErrorInfo(e instanceof PlanApiError ? e.code : null);
        setState({ status: 'error', message: info.message });
      });
    return () => {
      cancelled = true;
    };
  }, [planId, attempt]);

  const view: PlanView | null = useMemo(
    () => {
      if (state.status !== 'ready') return null;
      const view = toPlanView(state.plan, edits, contactEdits);
      const candidates = [...visibleEventCandidates(view, schedules.selections[view.planId], schedules.mergedEvents),
        ...items.flatMap(i => i.linkCandidate ? [i.linkCandidate] : [])];
      return withPreparationLinkReviews(view, preparationLinks.links[view.planId] ?? {}, candidates);
    },
    [state, edits, contactEdits, preparationLinks.links, items, schedules.selections, schedules.mergedEvents],
  );
  const retry = useCallback(() => setAttempt((n) => n + 1), []);

  return {
    status: state.status,
    plan: state.status === 'ready' ? state.plan : null,
    view,
    errorMessage: state.status === 'error' ? state.message : null,
    retry,
  };
}
