import assert from 'node:assert/strict';
import test from 'node:test';
import { applyAutomaticLinks, candidate, comparisonCandidates, eventCandidates, excludedInstruction, linkTargets, pendingPreparationInstructions, validTargets, withoutTarget, validLink, withPreparationLinkReviews, type LinkResult } from '../preparationLinks';
import type { PlanView } from '../viewModel';
import { candidateReadiness } from '../candidateReadiness';
import { changeChecklist, checklistDone, checklistKey } from '../../checklist/checklistScope';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { toPlanView } from '../viewModel';

const target = candidate({ key: 'd:p:a1', title: 'MRI', hospital: '검증병원', exam_name: 'MRI',
  date: '2026-12-10', time: '10:00', confirmed: true });
const result: LinkResult = { plan_id: 'p', fingerprint: 'input-v1', decisions: [{ instruction_id: 'i1',
  status: 'automatic', target_key: target.key, target_revision: target.revision, candidate_keys: [target.key],
  evidence_ids: ['e1'], reason: 'supported_target' }] };

test('inapplicable instructions do not ask for a target and are reconsidered after schedules change', () => {
  const excluded: LinkResult = { ...result, decisions: [{ ...result.decisions[0], status: 'not_applicable',
    target_key: null, target_revision: null, reason: 'different_target' }] };
  const links = applyAutomaticLinks({}, excluded, [target]);
  assert.ok(excludedInstruction(links.i1, [target]));
  assert.equal(excludedInstruction(links.i1, [candidate({ ...target, date: '2027-03-17' })]), false);
  const manual = { i1: { targets: [], mode: 'manual' as const } };
  assert.deepEqual(applyAutomaticLinks(manual, excluded, [target]), manual);
  assert.deepEqual(applyAutomaticLinks({}, { ...excluded, decisions: [{ ...excluded.decisions[0], evidence_ids: [] }] }, [target]), {});
});

test('a named clinic without a date is still identifiable for preparation links', () => {
  const plan = JSON.parse(readFileSync(resolve(process.cwd(), '../schema/examples/EX_NORMAL_001_v1_final_evidence_review.json'), 'utf8'));
  const view = toPlanView(plan);
  const event = view.events[0];
  event.examName = null;
  event.dateKey = null;
  event.dateReview = { needsReview: true, kind: 'content', label: '확인', message: '날짜 없음' };
  const candidates = eventCandidates(view);
  assert.equal(candidates[0].identity_confirmed, true);
  assert.equal(candidates[0].confirmed, false);
  assert.equal(candidates[0].date, null);
});

test('inapplicable guidance remains inspectable and exclusion is idempotent with duplicate candidates', () => {
  const view = preparationView();
  const item = view.linkableInstructions[0];
  const excluded: LinkResult = { ...result, decisions: [{ ...result.decisions[0], instruction_id: item.id,
    status: 'not_applicable', target_key: null, target_revision: null }] };
  const links = applyAutomaticLinks({}, excluded, [target]);
  const resolved = withPreparationLinkReviews(view, links, [target, target]);
  assert.ok(resolved.linkableInstructions.find(i => i.id === item.id)?.notApplicable);
  assert.ok(!resolved.unlinkedInstructions.some(i => i.id === item.id));
  assert.deepEqual(withPreparationLinkReviews(resolved, links, [target]), resolved);
  assert.equal(pendingPreparationInstructions(resolved, links, [target]).some(i => i.id === item.id), false);
  const restored = withPreparationLinkReviews(view, links, [candidate({ ...target, date: '2027-03-17' })]);
  assert.ok(!restored.linkableInstructions.find(i => i.id === item.id)?.notApplicable);
  assert.equal(view.linkableInstructions[0].notApplicable, undefined);
});

test('an uncertain exam cannot be identified from its clear department alone', () => {
  const plan = JSON.parse(readFileSync(resolve(process.cwd(), '../schema/examples/EX_NORMAL_001_v1_final_evidence_review.json'), 'utf8'));
  const view = toPlanView(plan);
  view.events[0].examName = { key: 'exam_name', label: '검사명', text: 'MRI 또는 CT',
    review: { needsReview: true, kind: 'content', label: '확인', message: null }, evidence: [] };
  assert.equal(eventCandidates(view)[0].identity_confirmed, false);
});

function preparationView(): PlanView {
  return toPlanView(JSON.parse(readFileSync(resolve(process.cwd(), '../schema/examples/EX_PREPARATION_GUIDE_001_v1.json'), 'utf8')));
}

test('aftercare compares past operations; ordinary preparation keeps future candidates', () => {
  const view = preparationView();
  const past = candidate({ ...target, key: 'm:operation', title: '백내장 수술', exam_name: '백내장 수술', date: '2026-12-01' });
  assert.deepEqual(comparisonCandidates([past, target], view, '2026-12-05'), [target]);
  view.linkableInstructions[0].category = 'care';
  assert.deepEqual(comparisonCandidates([past, target], view, '2026-12-05'), [past, target]);
  view.linkableInstructions[0].category = 'caution';
  view.linkableInstructions[0].evidence[0].text = '백내장 수술 후 안내';
  assert.deepEqual(comparisonCandidates([past, target], view, '2026-12-05'), [past, target]);
});

test('a saved past operation is asked first; once chosen the link stays valid and removes only the linking request', () => {
  const view = preparationView();
  const past = candidate({ ...target, key: 'm:operation', date: '2026-12-01' });
  const response: LinkResult = { ...result, plan_id: view.planId, decisions: [{ ...result.decisions[0],
    instruction_id: view.linkableInstructions[0].id, target_key: past.key, target_revision: past.revision }] };
  assert.deepEqual(applyAutomaticLinks({}, response, [past, target]), {});
  const links = { [view.linkableInstructions[0].id]: { targets: [{ key: past.key, revision: past.revision }], mode: 'manual' as const } };
  const resolved = withPreparationLinkReviews(view, links, [past, target]);
  assert.ok(validLink(links[view.linkableInstructions[0].id], [past, target]));
  assert.equal(resolved.linkableInstructions[0].linkReview?.needsReview, false);
  assert.equal(resolved.linkableInstructions[0].text, view.linkableInstructions[0].text);
  assert.ok(!pendingPreparationInstructions(resolved, links, [past, target]).some(i => i.id === view.linkableInstructions[0].id));
});

test('a rejected postoperative outpatient link cannot reappear from the original AI link', () => {
  const plan = JSON.parse(readFileSync(resolve(process.cwd(), '../schema/examples/EX_NORMAL_001_v1_final_evidence_review.json'), 'utf8'));
  const initial = toPlanView(plan);
  const event = initial.events.find(e => e.instructions.length)!;
  const item = event.instructions[0];
  const targets = eventCandidates(initial);
  const rejected: LinkResult = { ...result, plan_id: initial.planId, decisions: [{ ...result.decisions[0],
    instruction_id: item.id, status: 'confirm', reason: 'aftercare_target_mismatch', target_key: null, target_revision: null }] };
  const links = applyAutomaticLinks({}, rejected, targets);
  const resolved = withPreparationLinkReviews(initial, links, targets);
  assert.ok(!resolved.events.find(e => e.id === event.id)!.instructions.some(i => i.id === item.id));
  assert.ok(pendingPreparationInstructions(resolved, links, targets).some(i => i.id === item.id));
  const manual = { [item.id]: { targets: [{ key: targets[0].key, revision: targets[0].revision }], mode: 'manual' as const } };
  assert.deepEqual(applyAutomaticLinks(manual, rejected, targets), manual);
});

test('hospital reference guidance stays visible while undated appointments receive shared preparation and care', () => {
  const plan = JSON.parse(readFileSync(resolve(process.cwd(), '../schema/examples/EX_PREPARATION_GUIDE_001_v1.json'), 'utf8'));
  plan.document.doc_type = 'care_guide';
  plan.events = ['first', 'second'].map(event_id => ({ event_id, kind: 'exam', times: [], fields: {
    exam_name: { value: 'MRI', status: 'extracted', needs_review: false, review_reason: null, evidence_ids: [] },
    date: { value: null, status: 'needs_review', needs_review: true, review_reason: 'incomplete', evidence_ids: [] },
  } }));
  const source = { ...plan.instructions[0], applies_to: null, timing: null,
    status: 'extracted', needs_review: false, review_reason: null };
  plan.instructions = [
    { ...source, instruction_id: 'hours', category: 'other', text: '접수창구 평일 08:30~17:30', condition: null },
    { ...source, instruction_id: 'arrival', category: 'arrival', text: '검사 30분 전 도착하세요', condition: null },
    { ...source, instruction_id: 'care', category: 'care', text: '검사 후에는 충분히 쉬세요', condition: '검사 후' },
    { ...source, instruction_id: 'bring', category: 'bring', text: '신분증을 가져오세요', condition: null },
  ];
  const original = structuredClone(plan);
  const view = toPlanView(plan);
  assert.deepEqual(view.linkableInstructions.map(i => i.id), ['arrival', 'care', 'bring']);
  assert.equal(view.unlinkedInstructions.find(i => i.id === 'hours')?.group, 'know');
  const candidates = eventCandidates(view);
  assert.ok(candidates.every(c => c.identity_confirmed && c.date === null));
  const response: LinkResult = { plan_id: view.planId, fingerprint: 'combined-ui', decisions:
    view.linkableInstructions.map(i => ({ instruction_id: i.id, status: 'automatic',
      targets: candidates.map(c => ({ key: c.key, revision: c.revision })), target_key: null,
      target_revision: null, candidate_keys: candidates.map(c => c.key), evidence_ids: ['e1'], reason: 'common_visit' })) };
  const links = applyAutomaticLinks({}, response, candidates);
  const connected = withPreparationLinkReviews(view, links, candidates);
  assert.equal(pendingPreparationInstructions(connected, links, candidates).length, 0);
  for (const event of connected.events) {
    assert.deepEqual(event.instructions.map(i => i.id), ['arrival', 'care', 'bring']);
    assert.equal(event.instructions.find(i => i.id === 'care')?.condition, '검사 후');
    assert.equal(event.dateKey, null);
  }
  assert.ok(connected.unlinkedInstructions.some(i => i.id === 'hours' && i.group === 'know'));
  assert.deepEqual(plan, original);
});

test('postponed preparations remain available for linking without creating appointments', () => {
  const view = preparationView();
  const before = structuredClone(view);
  assert.ok(view.linkableInstructions.length > 0);
  const links = Object.fromEntries(view.linkableInstructions.map(i => [i.id, { targets: [], mode: 'manual' as const }]));
  assert.equal(pendingPreparationInstructions(view, links, []).length, view.linkableInstructions.length);
  assert.deepEqual(view, before);
  assert.equal(view.events.length, 0);
});

test('connected preparations are not pending and deleted or changed automatic targets need linking again', () => {
  const view = preparationView();
  const links = Object.fromEntries(view.linkableInstructions.map(i => [i.id,
    { target: target.key, revision: target.revision, mode: 'automatic' as const }]));
  assert.equal(pendingPreparationInstructions(view, links, [target]).length, 0);
  assert.equal(pendingPreparationInstructions(view, links, []).length, view.linkableInstructions.length);
  assert.equal(pendingPreparationInstructions(view, links, [candidate({ ...target, date: '2026-12-11' })]).length,
    view.linkableInstructions.length);
  delete links[view.linkableInstructions[0].id];
  assert.deepEqual(pendingPreparationInstructions(view, links, [target]).map(i => i.id), [view.linkableInstructions[0].id]);
});

test('manual and legacy connections use existing appointments and preserve content review', () => {
  const view = preparationView();
  const before = structuredClone(view);
  const links = Object.fromEntries(view.linkableInstructions.map(i => [i.id, { target: target.key, mode: 'manual' as const }]));
  assert.equal(pendingPreparationInstructions(view, links, [candidate({ ...target, date: '2026-12-11' })]).length, 0);
  assert.equal(pendingPreparationInstructions(view, {}, [target], target.key).length, 0);
  assert.equal(pendingPreparationInstructions(view, {}, [], target.key).length, view.linkableInstructions.length);
  assert.deepEqual(view, before);
});

test('original preparation links are not requested again unless explicitly removed', () => {
  const view = preparationView();
  view.linkableInstructions = [{ ...view.linkableInstructions[0], originalTargetKeys: [target.key] }];
  assert.equal(pendingPreparationInstructions(view, {}, [target]).length, 0);
  assert.equal(pendingPreparationInstructions(view, { [view.linkableInstructions[0].id]: { targets: [], mode: 'manual' } },
    [target]).length, 1);
});

test('missing or failed saved plans cannot masquerade as an empty candidate set', () => {
  const cache = new Map<string, unknown>();
  assert.deepEqual(candidateReadiness(['p1','p2'], cache), { loading: true, incomplete: false });
  cache.set('p1', {});
  assert.equal(candidateReadiness(['p1','p2'], cache).loading, true);
  cache.set('p2', 'error');
  assert.deepEqual(candidateReadiness(['p1','p2'], cache), { loading: false, incomplete: true });
  cache.set('p2', {});
  assert.deepEqual(candidateReadiness(['p1','p2'], cache), { loading: false, incomplete: false });
});

test('automatic links persist by instruction and require the exact appointment revision', () => {
  const state = applyAutomaticLinks({}, result, [target]);
  assert.equal(linkTargets(state.i1)[0].key, target.key);
  assert.ok(validLink(state.i1, [target]));
  const changed = candidate({ ...target, date: '2026-12-20' });
  assert.equal(validLink(state.i1, [changed]), false);
  assert.equal(validLink(state.i1, [target, changed]), false);
  assert.deepEqual(applyAutomaticLinks({}, result, [changed]), {});
  assert.equal(validLink(state.i1, []), false);
});

test('manual target and explicit unlink survive a delayed AI response', () => {
  for (const value of [null, 'm:chosen']) {
    const current = { i1: { target: value, revision: null, mode: 'manual' as const } };
    assert.deepEqual(applyAutomaticLinks(current, result, [target]), current);
  }
});

test('different instructions can attach to different appointments without bulk replacement', () => {
  const current = { i2: { target: 'other', revision: 'v1', mode: 'manual' as const } };
  const state = applyAutomaticLinks(current, result, [target]);
  assert.equal(linkTargets(state.i1)[0].key, target.key);
  assert.deepEqual(state.i2, current.i2);
});

test('ambiguous result removes an earlier automatic match but retains manual choices', () => {
  const current = applyAutomaticLinks({}, result, [target]);
  const ambiguous: LinkResult = { ...result, decisions: [{ ...result.decisions[0], status: 'confirm', target_key: null }] };
  assert.deepEqual(applyAutomaticLinks(current, ambiguous, [target]), {});
});

test('a completed link clears only target review; reading warnings and conditions remain', () => {
  const makeItem = (id: string, kind: 'link' | 'content') => ({ id, text: '금식하지 않아도 됩니다.',
    condition: '이 검사만 받는 경우', important: true, group: 'keep' as const, categoryLabel: '금식', evidence: [],
    review: { needsReview: true, kind, label: '확인', message: '확인' } });
  const view: PlanView = { planId: 'guide', hospital: '검증병원', events: [], contacts: [], outOfScope: false, mixed: false,
    reviewCount: 2, unlinkedInstructions: [makeItem('i1', 'link'), makeItem('i2', 'content')],
    linkableInstructions: [makeItem('i1', 'link'), makeItem('i2', 'content')] };
  const links = { i1: { target: target.key, revision: target.revision, mode: 'automatic' as const },
    i2: { target: target.key, revision: target.revision, mode: 'automatic' as const } };
  const connected = withPreparationLinkReviews(view, links, [target]);
  assert.equal(connected.reviewCount, 1);
  assert.equal(connected.linkableInstructions[0].review.needsReview, false);
  assert.equal(connected.linkableInstructions[1].review.needsReview, true);
  assert.equal(connected.linkableInstructions[0].text, view.linkableInstructions[0].text);
  assert.equal(connected.linkableInstructions[0].condition, view.linkableInstructions[0].condition);
  assert.equal(view.reviewCount, 2);
});

test('common links save the full target set and reject partially stale responses', () => {
  const second = candidate({ ...target, key: 'd:p:a2', exam_name: 'CT', title: 'CT' });
  const common: LinkResult = { ...result, decisions: [{ ...result.decisions[0], target_key: null,
    targets: [target, second].map(t => ({ key: t.key, revision: t.revision })) }] };
  const links = applyAutomaticLinks({}, common, [target, second]);
  assert.equal(linkTargets(links.i1).length, 2);
  const restored = JSON.parse(JSON.stringify(links));
  assert.ok(validLink(restored.i1, [target, second]));
  assert.equal(validLink(restored.i1, [target]), false);
  assert.deepEqual(validTargets(restored.i1, [target]).map(t => t.key), [target.key]);
  assert.deepEqual(applyAutomaticLinks({}, common, [target]), {});
  const unlinked = withoutTarget(links.i1, target.key);
  assert.deepEqual(linkTargets(unlinked).map(t => t.key), [second.key]);
  assert.deepEqual(applyAutomaticLinks({ i1: unlinked }, common, [target, second]).i1, unlinked);
});

test('existing connections are preserved when the server declines to expand scope', () => {
  const current = applyAutomaticLinks({}, result, [target]);
  const unchanged: LinkResult = { ...result, decisions: [{ ...result.decisions[0], status: 'unchanged' }] };
  assert.deepEqual(applyAutomaticLinks(current, unchanged, [target]), current);
});

test('same-plan common instructions appear once per target and manual unlink affects only that target', () => {
  const item = { id: 'i1', text: '신분증을 가져오세요.', condition: null, important: false, categoryLabel: '준비물', evidence: [],
    originalTargetKeys: ['d:p:a1'], review: { needsReview: false, kind: 'none' as const, label: null, message: null } };
  const view = { planId: 'p', hospital: '검증병원', events: ['a1','a2','a3'].map(id => ({
    id, instructions: id === 'a1' ? [item] : [], reviewCount: 0,
    dateReview: { needsReview: false }, details: [], times: [],
  })), linkableInstructions: [item], unlinkedInstructions: [], contacts: [], reviewCount: 0,
    outOfScope: false, mixed: false } as unknown as PlanView;
  const second = candidate({ ...target, key: 'd:p:a2' });
  const link = { targets: [target, second].map(c => ({ key: c.key, revision: c.revision })), mode: 'automatic' as const };
  const connected = withPreparationLinkReviews(view, { i1: link }, [target, second]);
  assert.deepEqual(connected.events.map(e => e.instructions.length), [1,1,0]);
  const removed = withPreparationLinkReviews(view, { i1: withoutTarget(link, target.key) }, [target, second]);
  assert.deepEqual(removed.events.map(e => e.instructions.length), [0,1,0]);
  assert.deepEqual(view.events.map(e => e.instructions.length), [1,0,0]);
});

test('completion belongs to each appointment; legacy single-target completion can be unchecked', () => {
  const first = checklistKey('guide', 'd:p:first'), second = checklistKey('guide', 'd:p:second');
  const stored = new Map([[first, changeChecklist(new Set(), 'i1', false)]]);
  assert.equal(checklistDone(stored.get(first)!, new Set(), [], 'i1'), true);
  assert.equal(checklistDone(stored.get(second) ?? new Set(), new Set(), [], 'i1'), false);
  const legacy = new Set(['i1']);
  assert.equal(checklistDone(new Set(), legacy, ['i1'], 'i1'), true);
  assert.equal(checklistDone(new Set(), legacy, [], 'i1'), false);
  const unchecked = new Set(JSON.parse(JSON.stringify([...changeChecklist(new Set(), 'i1', true)])) as string[]);
  assert.equal(checklistDone(unchecked, legacy, ['i1'], 'i1'), false);
});
