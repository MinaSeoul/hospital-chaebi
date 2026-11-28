import { useEffect, useMemo, useState } from 'react';

import type { VisitPlan } from '../../types/visitPlan';
import { loadPlan, useDateEdits } from '../plan/planStore';
import { linkedGuideInstructions, toPlanView, type InstructionView } from '../plan/viewModel';
import { useScheduleStore } from '../schedule/scheduleStore';

/**
 * 일정에 연결한 준비 안내문의 준비사항 (화면의 ‘연결한 안내문의 준비사항’과 같은 목록).
 * 공유 문구에 함께 넣기 위해 쓴다. 불러오지 못한 안내문은 건너뛴다.
 */
export function useLinkedInstructions(scheduleKey: string): InstructionView[] {
  const { guideLinks } = useScheduleStore();
  const edits = useDateEdits();
  const idsKey = Object.entries(guideLinks)
    .filter(([, key]) => key === scheduleKey)
    .map(([id]) => id)
    .sort()
    .join('\n');
  const [plans, setPlans] = useState<VisitPlan[]>([]);

  useEffect(() => {
    const ids = idsKey ? idsKey.split('\n') : [];
    let cancelled = false;
    Promise.all(ids.map(id => loadPlan(id).catch(() => null))).then(results => {
      if (!cancelled) setPlans(results.filter((plan): plan is VisitPlan => plan !== null));
    });
    return () => {
      cancelled = true;
    };
  }, [idsKey]);

  return useMemo(() => plans.flatMap(plan => linkedGuideInstructions(toPlanView(plan, edits))), [plans, edits]);
}
