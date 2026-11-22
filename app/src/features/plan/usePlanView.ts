import { useCallback, useEffect, useMemo, useState } from 'react';

import { getPlan, PlanApiError } from '../../api/plans';
import type { VisitPlan } from '../../types/visitPlan';
import { toPlanView, type PlanView } from './viewModel';

type State =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; plan: VisitPlan };

/** 분석 결과를 불러와 화면용 모델로 돌려준다. 오류 문구는 쉬운 한국어로 바꾼다. */
export function usePlanView(planId: string | undefined) {
  const [state, setState] = useState<State>({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!planId) {
      setState({ status: 'error', message: '결과를 찾을 수 없어요.' });
      return;
    }
    let cancelled = false;
    setState({ status: 'loading' });
    getPlan(planId)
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
    () => (state.status === 'ready' ? toPlanView(state.plan) : null),
    [state],
  );
  const retry = useCallback(() => setAttempt((n) => n + 1), []);

  return {
    status: state.status,
    view,
    errorMessage: state.status === 'error' ? state.message : null,
    retry,
  };
}
