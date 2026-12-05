import type { ManualSchedule } from '../schedule/manualSchedule';
import type { PlanView } from './viewModel';
import { resolveInstructionLink } from './instructionReview';
import { withInstructionReviewCounts } from './eventDisplay';
import { linkCategory, type LinkCategory } from './scheduleCategory';

export interface LinkCandidate {
  key: string;
  title: string;
  hospital: string | null;
  exam_name: string | null;
  department?: string | null;
  identity_confirmed?: boolean;
  /** 진료·검사·수술·입원 중 어떤 일정인지. 안내의 종류와 먼저 맞춰 본다. */
  category?: LinkCategory;
  date: string | null;
  time: string | null;
  confirmed: boolean;
  revision: string;
}
export interface LinkDecision {
  instruction_id: string;
  status: 'automatic' | 'confirm' | 'unresolved' | 'unchanged' | 'not_applicable';
  targets?: LinkTarget[];
  target_key: string | null;
  target_revision: string | null;
  candidate_keys: string[];
  evidence_ids: string[];
  reason: string;
  /** 이 안내가 어떤 일정을 위한 것인지(원문 근거가 있을 때만) */
  event_category?: LinkCategory;
  /** 같은 종류의 일정 중 권할 만한 것, 비슷한 순 */
  ranked_keys?: string[];
  source_ids?: string[];
  care_phase?: 'before' | 'after' | 'visit' | 'unspecified';
}
export interface LinkResult {
  plan_id: string;
  fingerprint: string;
  decisions: LinkDecision[];
}
export interface LinkTarget { key: string; revision: string | null }
export interface InstructionLink {
  targets?: LinkTarget[];
  target?: string | null;
  revision?: string | null;
  mode: 'automatic' | 'manual';
  excludedFor?: string;
}
export type InstructionLinks = Record<string, Record<string, InstructionLink>>;

export function candidate(value: Omit<LinkCandidate, 'revision'>): LinkCandidate {
  const { key, title, hospital, exam_name, department, identity_confirmed, category, date, time, confirmed } = value;
  const fields = { key, title, hospital, exam_name, department, identity_confirmed, category, date, time, confirmed };
  return { ...fields, revision: JSON.stringify(fields) };
}

export function manualCandidate(item: ManualSchedule): LinkCandidate {
  return candidate({ key: `m:${item.id}`, title: item.title, hospital: item.hospital?.trim() || null,
    exam_name: item.title, category: linkCategory(item.title), date: item.dateKey, time: item.time, confirmed: true });
}

export function eventCandidate(view: PlanView, event: PlanView['events'][number]): LinkCandidate {
  const department = event.details.find(field => field.label === '진료과');
  return candidate({
    key: `d:${view.planId}:${event.id}`, title: event.title, hospital: view.hospital,
    exam_name: event.examName?.text ?? null, department: department?.text ?? null,
    identity_confirmed: event.examName?.text ? !event.examName.review.needsReview
      : !!department?.text && !department.review.needsReview,
    category: linkCategory(event.title, event.kindLabel),
    date: event.dateReview.needsReview ? null : event.dateKey,
    time: event.times.some(time => time.review.needsReview) ? null : event.startTime,
    confirmed: !!event.dateKey && !event.dateReview.needsReview && !!event.examName?.text &&
      !event.examName.review.needsReview,
  });
}

export function eventCandidates(view: PlanView): LinkCandidate[] {
  return view.events.map(event => eventCandidate(view, event));
}

export function candidateSnapshot(candidates: LinkCandidate[]) {
  return JSON.stringify([...new Map(candidates.map(c => [c.key, c.revision])).entries()]
    .sort((a, b) => a[0].localeCompare(b[0])));
}

export function comparisonCandidates(candidates: LinkCandidate[], view: PlanView | null, today: string): LinkCandidate[] {
  const aftercare = view?.linkableInstructions.some(item => item.category === 'care' ||
    /(?:수술|시술|검사|마취|퇴원|귀가)\s*후|퇴원\s*(?:안내|주의|생활)|회복기/.test(
      [item.text, item.condition, ...item.evidence.map(e => e.text)].filter(Boolean).join('\n')));
  return candidates.filter(c => aftercare || !c.date || c.date >= today || c.key.startsWith(`d:${view?.planId}:`));
}

export function excludedInstruction(link: InstructionLink | undefined, candidates: LinkCandidate[]) {
  return link?.mode === 'automatic' && link.excludedFor === candidateSnapshot(candidates);
}

export function linkTargets(link: InstructionLink | undefined): LinkTarget[] {
  return link?.targets ?? (link?.target ? [{ key: link.target, revision: link.revision ?? null }] : []);
}

export function validTargets(link: InstructionLink | undefined, candidates: LinkCandidate[]): LinkTarget[] {
  const byKey = new Map(candidates.map(item => [item.key, item]));
  return linkTargets(link).filter(t => {
    const candidate = byKey.get(t.key);
    return candidate && (link?.mode === 'manual' || candidate.revision === t.revision);
  });
}

export function validLink(link: InstructionLink | undefined, candidates: LinkCandidate[]) {
  const targets = linkTargets(link);
  return targets.length > 0 && validTargets(link, candidates).length === targets.length;
}

export function originalLink(item: PlanView['linkableInstructions'][number], candidates: LinkCandidate[]): InstructionLink | undefined {
  const targets = candidates.filter(c => item.originalTargetKeys?.includes(c.key)).map(c => ({ key: c.key, revision: c.revision }));
  return targets.length ? { targets, mode: 'automatic' } : undefined;
}

export function pendingPreparationInstructions(view: PlanView, links: Record<string, InstructionLink>,
  candidates: LinkCandidate[], legacyTarget?: string) {
  return view.linkableInstructions.filter(item => {
    if (excludedInstruction(links[item.id], candidates)) return false;
    if (item.originalTargetKeys?.length && !links[item.id]) return false;
    const link = legacyTarget && !item.originalTargetKeys?.length
      ? { target: legacyTarget, mode: 'manual' as const } : links[item.id];
    return !validLink(link, candidates);
  });
}

export function withoutTarget(link: InstructionLink | undefined, key: string): InstructionLink {
  return { targets: linkTargets(link).filter(t => t.key !== key), mode: 'manual' };
}

export function visibleEventCandidates(view: PlanView, selected: string[] | undefined,
  merged: readonly { planId: string; eventId: string }[]): LinkCandidate[] {
  const ids = new Set(view.events.filter(event => (!selected || selected.includes(event.id)) &&
    !merged.some(item => item.planId === view.planId && item.eventId === event.id)).map(event => `d:${view.planId}:${event.id}`));
  return eventCandidates(view).filter(item => ids.has(item.key));
}

export function withPreparationLinkReviews(view: PlanView, links: Record<string, InstructionLink>, candidates: LinkCandidate[]): PlanView {
  const excluded = new Set(view.linkableInstructions.filter(i => excludedInstruction(links[i.id], candidates)).map(i => i.id));
  const resolved = new Set(view.linkableInstructions.filter(i => (i.linkReview?.needsReview || i.review.kind === 'link') &&
    validLink(links[i.id], candidates)).map(i => i.id));
  const clearLinkReview = (item: PlanView['linkableInstructions'][number]) => resolved.has(item.id)
    ? resolveInstructionLink(item) : item;
  const events = withInstructionReviewCounts(view.events.map(event => {
    const key = `d:${view.planId}:${event.id}`;
    const retained = event.instructions.filter(i => !excluded.has(i.id) &&
      !(links[i.id]?.mode === 'manual' || links[i.id]?.targets?.length === 0 || validLink(links[i.id], candidates)));
    const added = view.linkableInstructions.filter(i => links[i.id] &&
      validTargets(links[i.id], candidates).some(t => t.key === key)).map(clearLinkReview);
    const instructions = [...new Map([...retained, ...added].map(i => [i.id, i])).values()];
    return { ...event, instructions };
  }));
  const cleared = view.linkableInstructions.filter(i => (resolved.has(i.id) && !clearLinkReview(i).review.needsReview) ||
    (excluded.has(i.id) && !i.notApplicable && i.review.needsReview)).length;
  const restored = view.linkableInstructions.filter(i => i.notApplicable && !excluded.has(i.id) && i.review.needsReview).length;
  return { ...view, events, reviewCount: Math.max(0, view.reviewCount - cleared + restored),
    linkableInstructions: view.linkableInstructions.map(i => excluded.has(i.id)
      ? { ...i, notApplicable: true } : clearLinkReview(i.notApplicable ? { ...i, notApplicable: false } : i)),
    unlinkedInstructions: view.unlinkedInstructions.filter(i => !excluded.has(i.id)).map(clearLinkReview) };
}

export function applyAutomaticLinks(current: Record<string, InstructionLink>, result: LinkResult,
  candidates: LinkCandidate[]): Record<string, InstructionLink> {
  const next = { ...current };
  for (const decision of result.decisions) {
    const id = decision.instruction_id;
    if (current[id]?.mode === 'manual') continue;
    if (decision.status === 'unchanged') continue;
    if (decision.status === 'not_applicable' && decision.evidence_ids.length && candidates.length) {
      next[id] = { targets: [], mode: 'automatic', excludedFor: candidateSnapshot(candidates) };
      continue;
    }
    const targets = decision.targets ?? (decision.target_key ? [{ key: decision.target_key, revision: decision.target_revision }] : []);
    // 다른 안내문·직접 입력한 일정에는 묻고 나서 연결한다. 같은 안내문의 일정만 자동으로 연결한다.
    if (decision.status === 'automatic' && targets.length && new Set(targets.map(t => t.key)).size === targets.length &&
      targets.every(t => t.key.startsWith(`d:${result.plan_id}:`)) &&
      targets.every(t => candidates.some(c => c.key === t.key && c.revision === t.revision))) {
      next[id] = { targets, mode: 'automatic' };
    } else if (decision.reason === 'aftercare_target_mismatch') {
      next[id] = { targets: [], mode: 'automatic' };
    } else delete next[id];
  }
  return next;
}

export function linkReason(reason: string): string {
  const messages: Record<string, string> = {
    multiple_candidates: '같은 검사가 여러 번 있어요. 적용할 일정을 골라 주세요.',
    unproven_common_scope: '여러 일정에 함께 적용되는지 확인해 주세요.',
    unclear_common_scope: '공통 안내의 대상과 예외를 확인해 주세요.',
    outside_document_scope: '이 안내문에 해당하는 일정을 골라 주세요.',
    procedure_variant: '검사 방법이나 부위가 같은지 확인해 주세요.',
    date_conflict: '안내문과 일정의 날짜가 달라요.',
    time_condition: '오전·오후 검사 조건과 예약 시간을 확인해 주세요.',
    excluded_target: '이 검사에는 적용하지 않는다는 안내가 있어요. 대상을 확인해 주세요.',
    unconfirmed_schedule: '어떤 진료나 검사인지 확인해 주세요.',
    hospital_unconfirmed: '어느 병원 안내인지 확인해 주세요.',
    no_candidates: '연결할 일정이 없어요. 해당 일정을 먼저 추가해 주세요.',
    aftercare_required: '지난 일정에는 해당 검사·수술 후 안내를 연결할 수 있어요.',
    unproven_aftercare: '어느 검사·수술 후 안내인지 확인해 주세요.',
    aftercare_target_mismatch: '이 안내에 해당하는 검사·수술 일정을 골라 주세요.',
    comparison_limit: '비교할 일정이 많아요. 적용할 일정을 직접 골라 주세요.',
    confirm_other_schedule: '이미 저장된 일정과 같은지 확인해 주세요.',
    category_mismatch: '안내와 종류가 다른 일정이에요. 맞는 일정을 골라 주세요.',
  };
  return messages[reason] ?? '어느 일정에 필요한 안내인지 골라 주세요.';
}

export interface LinkSuggestions {
  /** 이 안내가 어떤 일정을 위한 것인지. 알 수 없으면 'unknown' */
  category: LinkCategory;
  /** 가장 비슷한 일정. 없으면 null */
  best: LinkCandidate | null;
  /** 같은 종류에서 권하는 일정, 비슷한 순으로 최대 3개 */
  recommended: LinkCandidate[];
  /** ‘다른 일정에서 찾기’에서 보여 줄 나머지 일정 */
  others: LinkCandidate[];
}

const MAX_RECOMMENDED = 3;

/**
 * 고르는 목록을 단계로 나눈다. 처음에는 같은 종류에서 권하는 일정만 최대 3개 보여 주고,
 * 종류가 다르거나 지난·다른 날짜 일정은 ‘다른 일정에서 찾기’를 눌렀을 때만 보여 준다.
 */
export function linkSuggestions(decision: LinkDecision | undefined, options: LinkCandidate[]): LinkSuggestions {
  const byKey = new Map(options.map(c => [c.key, c]));
  const recommended = (decision?.ranked_keys ?? []).flatMap(key => byKey.get(key) ?? []).slice(0, MAX_RECOMMENDED);
  const shown = new Set(recommended.map(c => c.key));
  const others = options.filter(c => !shown.has(c.key))
    .sort((a, b) => (a.date ?? '9999-12-31').localeCompare(b.date ?? '9999-12-31') || a.key.localeCompare(b.key));
  return { category: decision?.event_category ?? 'unknown', best: recommended[0] ?? null, recommended, others };
}

/**
 * 안내문 한 장에 한 번만 묻기 위해, 아직 연결하지 않은 안내들이 가장 많이 가리키는 일정을 고른다.
 * 그 일정을 1순위로 꼽은 안내만 함께 연결한다.
 */
export function documentSuggestion(decisions: LinkDecision[], instructionIds: string[], options: LinkCandidate[]) {
  const byKey = new Map(options.map(c => [c.key, c]));
  const counts = new Map<string, string[]>();
  for (const decision of decisions) {
    if (!instructionIds.includes(decision.instruction_id) || decision.status !== 'confirm') continue;
    const key = decision.ranked_keys?.find(k => byKey.has(k));
    const group = JSON.stringify([key, decision.source_ids?.slice().sort() ?? []]);
    if (key) counts.set(group, [...(counts.get(group) ?? []), decision.instruction_id]);
  }
  const [group, ids] = [...counts.entries()].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]))[0] ?? [];
  if (!group || !ids) return null;
  const [key] = JSON.parse(group);
  const aftercare = ids.every(id => decisions.find(d => d.instruction_id === id)?.care_phase === 'after');
  return { target: byKey.get(key)!, instructionIds: ids, aftercare };
}

export function preparationLinkQuestion(view: PlanView, links: Record<string, InstructionLink>,
  candidates: LinkCandidate[], result: LinkResult | null, legacyTarget?: string) {
  const waiting = pendingPreparationInstructions(view, links, candidates, legacyTarget)
    .filter(i => links[i.id]?.mode !== 'manual').map(i => i.id);
  const decisions = result?.decisions.map(decision => {
    if (decision.source_ids?.length) return decision;
    const item = view.linkableInstructions.find(i => i.id === decision.instruction_id);
    const sources = item?.evidence.flatMap(e => e.image?.sourceDocumentId ?? (e.page ? `page:${e.page}` : [])) ?? [];
    return { ...decision, source_ids: [...new Set(sources.length ? sources : [decision.instruction_id])] };
  });
  return decisions ? documentSuggestion(decisions, waiting, candidates) : null;
}
