import type { VisitPlan } from '../types/visitPlan';
import exNormal001 from './EX_NORMAL_001.json';
import { variantPlans } from './variants';

/**
 * 목 데이터. 원본은 저장소의 schema/examples/ 에 있으며 이 폴더의 JSON은 그 사본이다.
 * 예시 JSON이 갱신되면 두 곳을 함께 갱신한다.
 */
export const mockPlans: Record<string, VisitPlan> = {
  [exNormal001.document_id]: exNormal001 as VisitPlan,
  ...variantPlans,
};

export const DEFAULT_MOCK_ID = exNormal001.document_id;
