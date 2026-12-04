import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { VisitPlan } from '../../../types/visitPlan';
import { applyDateEdits, editKey } from '../planEdits';
import { toPlanView } from '../viewModel';
import { eventCandidates, withPreparationLinkReviews } from '../preparationLinks';
import { withInstructionReviewCounts } from '../eventDisplay';

const ok = { confidence: null, status: 'extracted', evidence_ids: [], needs_review: false, review_reason: null };

function plan(): VisitPlan {
  const event = (id: string, date: string) => ({
    event_id: id, kind: 'exam', fields: { date: { ...ok, value: date } }, times: [],
  });
  return {
    schema_version: '1.1', document_id: 'p',
    document: { hospital: 'H', doc_type: 'exam_appointment', source_type: 'paper_photo', pages: [], completeness: 'complete', group_id: null },
    evidence: [], contacts: [],
    events: [event('e2', '2027-03-03'), event('e1', '2027-03-02'), event('e3', '2027-03-04')],
    instructions: [
      { ...ok, instruction_id: 'i1', category: 'bring', text: '이 안내문을 꼭 지참하여 주십시오.', condition: null,
        applies_to: ['e1', 'e2', 'e3'], timing: null, needs_review: true, review_reason: 'insufficient_evidence' },
    ],
  } as unknown as VisitPlan;
}

test('a flagged instruction shared by several events is counted on the first event only', () => {
  const view = toPlanView(plan());
  assert.deepEqual(view.events.map((e) => [e.id, e.reviewCount]), [['e1', 1], ['e2', 0], ['e3', 0]]);
  assert.equal(view.reviewCount, 1);
  assert.equal(view.events[1].instructions[0].review.needsReview, true);
});

test('opening only the second event can review and resolve a shared instruction', () => {
  const view = toPlanView(plan());
  const second = view.events.find((e) => e.id === 'e2')!;
  assert.equal(second.reviewCount, 0);
  assert.equal(second.reviewCount + second.sharedReviewCount, 1);
  assert.deepEqual(second.instructions.filter((i) => i.review.needsReview).map((i) => i.id), ['i1']);
  assert.deepEqual(view.events.map((e) => e.reviewCount + e.sharedReviewCount), [1, 1, 1]);

  const edits = { [editKey('p', 'e2')]: { confirmed: ['instruction:i1'] } };
  const confirmed = toPlanView(plan(), edits);
  assert.deepEqual(confirmed.events.map((e) => e.reviewCount + e.sharedReviewCount), [0, 0, 0]);
  assert.equal(confirmed.reviewCount, 0);
  assert.equal(applyDateEdits(plan(), edits).instructions[0].needs_review, false);
});

test('confirming it on one event clears it everywhere', () => {
  const edits = { [editKey('p', 'e1')]: { confirmed: ['instruction:i1'] } };
  const view = toPlanView(plan(), edits);
  assert.deepEqual(view.events.map((e) => e.reviewCount), [0, 0, 0]);
  assert.equal(view.reviewCount, 0);
  assert.equal(applyDateEdits(plan(), edits).instructions[0].needs_review, false);
});

test('automatic links retain one list warning and a review action on every linked event', () => {
  const view = toPlanView(plan());
  const candidates = eventCandidates(view);
  const links = { i1: { mode: 'automatic' as const, targets: candidates.map(c => ({ key: c.key, revision: c.revision })) } };
  const connected = withPreparationLinkReviews(view, links, candidates);
  assert.deepEqual(connected.events.map(e => e.reviewCount), [1, 0, 0]);
  assert.deepEqual(connected.events.map(e => e.reviewCount + e.sharedReviewCount), [1, 1, 1]);
  assert.equal(connected.reviewCount, 1);
  assert.deepEqual(withPreparationLinkReviews(connected, links, candidates), connected);
  assert.ok(connected.events.every(e => e.instructions[0].contentReview?.needsReview));
});

test('moving a common instruction moves its warning without erasing content review', () => {
  const view = toPlanView(plan());
  const candidates = eventCandidates(view);
  const second = candidates.find(c => c.key === 'd:p:e2')!;
  const links = { i1: { mode: 'manual' as const, targets: [{ key: second.key, revision: second.revision }] } };
  const connected = withPreparationLinkReviews(view, links, candidates);
  assert.deepEqual(connected.events.map(e => [e.instructions.length, e.reviewCount, e.sharedReviewCount]),
    [[0, 0, 0], [1, 1, 0], [0, 0, 0]]);
  assert.equal(connected.reviewCount, 1);
});

test('hiding the first event keeps the common review visible on the remaining schedule', () => {
  const view = toPlanView(plan());
  const visible = withInstructionReviewCounts(view.events.filter(e => e.id !== 'e1'));
  assert.deepEqual(visible.map(e => [e.id, e.reviewCount, e.sharedReviewCount]), [['e2', 1, 0], ['e3', 0, 1]]);
  assert.equal(view.events[1].reviewCount, 0);
});
