import type { VisitPlan } from '../../types/visitPlan';

export function standaloneGuide(plan: VisitPlan) {
  if (plan.document.doc_type === 'out_of_scope' || plan.events.length || !plan.instructions.length) return null;
  const title = plan.document.doc_type === 'care_guide' ? '검사 후 관리 안내' : '준비·생활 안내';
  return { planId: plan.document_id, title, hospital: plan.document.hospital, count: plan.instructions.length };
}
