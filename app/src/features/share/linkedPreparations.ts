import type { VisitPlan } from '../../types/visitPlan';
import type { DateEdits } from '../plan/planEdits';
import { linkedGuideInstructions, toPlanView } from '../plan/viewModel';
import { linkTargets, validTargets, type InstructionLinks, type LinkCandidate } from '../plan/preparationLinks';

export function linkedPlanIds(scheduleKey: string, guideLinks: Record<string, string>, links: InstructionLinks): string[] {
  return [...new Set([...Object.entries(guideLinks).filter(([, key]) => key === scheduleKey).map(([id]) => id),
    ...Object.entries(links).filter(([id, values]) => !guideLinks[id] &&
      Object.values(values).some(link => linkTargets(link).some(t => t.key === scheduleKey))).map(([id]) => id)])]
    .filter(id => !scheduleKey.startsWith(`d:${id}:`)).sort();
}

export function linkedPreparationGroups(scheduleKey: string, plans: VisitPlan[], edits: DateEdits,
  guideLinks: Record<string, string>, links: InstructionLinks, candidates: LinkCandidate[]) {
  return plans.map(plan => {
    const view = toPlanView(plan, edits);
    const instructions = linkedGuideInstructions(view).filter(i => (guideLinks[plan.document_id] === scheduleKey && !i.originalTargetKeys?.length) ||
      (!guideLinks[plan.document_id] && validTargets(links[plan.document_id]?.[i.id], candidates).some(t => t.key === scheduleKey)));
    return { planId: plan.document_id, view, instructions,
      automatic: !guideLinks[plan.document_id] && instructions.some(i => links[plan.document_id]?.[i.id]?.mode === 'automatic') };
  }).filter(group => group.instructions.length > 0);
}
