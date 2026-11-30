import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { VisitPlan } from '../../../types/visitPlan';
import { applyDateEdits, editKey } from '../planEdits';
import { toPlanView } from '../viewModel';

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
