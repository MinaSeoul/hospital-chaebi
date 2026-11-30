import type { VisitEvent, VisitPlan } from '../../types/visitPlan';

export function eventSourcePages(plan: VisitPlan, event: VisitEvent): string[] {
  const ids = new Set([...Object.values(event.fields), ...event.times].flatMap(field => field?.evidence_ids ?? []));
  const pageNumbers = new Set(plan.evidence.filter(item => ids.has(item.id)).map(item => item.page));
  const documents = new Map<string, number>();
  const labels: string[] = [];
  for (const page of plan.document.pages) {
    const match = /^(.+)_p(\d+)$/i.exec(page.masked_image_id);
    if (match && !documents.has(match[1])) documents.set(match[1], documents.size + 1);
    if (pageNumbers.has(page.number)) labels.push(match
      ? `안내문 ${documents.get(match[1])} · ${Number(match[2])}장째` : `원문 사진 ${page.number}장째`);
  }
  return labels;
}
