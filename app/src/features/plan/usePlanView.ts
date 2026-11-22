import { useCallback, useEffect, useMemo, useState } from 'react';

import { PlanApiError } from '../../api/plans';
import type { VisitPlan } from '../../types/visitPlan';
import { applyDateEdits } from './planEdits';
import { loadPlan, useDateEdits } from './planStore';
import { toPlanView, type PlanView } from './viewModel';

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

  useEffect(() => {
    if (!planId) {
      setState({ status: 'error', message: '결과를 찾을 수 없어요.' });
      return;
    }
    let cancelled = false;
    setState({ status: 'loading' });
    loadPlan(planId)
      .then((plan) => !cancelled && setState({ status: 'ready', plan }))
      .catch((e: unknown) => {
        if (cancelled) return;
        const message =
          e instanceof PlanApiError && e.code === 'not_found'
            ? '결과를 찾을 수 없어요.'
            : '결과를 불러오지 못했어요. 잠시 후 다시 시도해 주세요.';
        setState({ status: 'error', message });
      });
    return () => {
      cancelled = true;
    };
  }, [planId, attempt]);

  const view: PlanView | null = useMemo(
    () => (state.status === 'ready' ? toPlanView(applyDateEdits(state.plan, edits)) : null),
    [state, edits],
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
