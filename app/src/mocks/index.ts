import type { VisitPlan } from '../types/visitPlan';
import { DEMO_MOCK_ID, demoPlan } from './demo';
import exNormal001 from './EX_NORMAL_001.json';

/**
 * 목 데이터. 원본은 저장소의 schema/examples/ 에 있으며 이 폴더의 JSON은 그 사본이다.
 * 예시 JSON이 갱신되면 두 곳을 함께 갱신한다.
 */
export const GUIDE_MOCK_ID = 'EX_GUIDE_ONLY';
export const mockPlans: Record<string, VisitPlan> = {
  [exNormal001.document_id]: exNormal001 as VisitPlan,
  [GUIDE_MOCK_ID]: {
    ...demoPlan, document_id: GUIDE_MOCK_ID, events: [],
    instructions: demoPlan.instructions.filter(item => item.category === 'bring').map(item => ({ ...item, applies_to: null, timing: null })),
  },
  [DEMO_MOCK_ID]: demoPlan,
};

export const DEFAULT_MOCK_ID = exNormal001.document_id;
/** 시연용 일정(2026년 11월 28일) */
export { DEMO_MOCK_ID };
