import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { VisitPlan } from '../../../types/visitPlan';
import { groupByDay } from '../dayGroups';
import { editKey } from '../planEdits';
import { toPlanView } from '../viewModel';

const ok = { confidence: null, status: 'extracted', evidence_ids: [], needs_review: false, review_reason: null };
const event = (id: string, date: string | null, exam?: { value: string; review?: boolean }) => ({
  event_id: id, kind: 'exam', times: [],
  fields: {
    ...(date ? { date: { ...ok, value: date } } : {}),
    ...(exam ? { exam_name: { ...ok, value: exam.value, needs_review: !!exam.review, review_reason: exam.review ? 'insufficient_evidence' : null } } : {}),
  },
});
const plan = (events: unknown[]) => ({
  schema_version: '1.1', document_id: 'p',
  document: { hospital: 'H', doc_type: 'exam_appointment', source_type: 'paper_photo', pages: [], completeness: 'complete', group_id: null },
  evidence: [], contacts: [], instructions: [], events,
}) as unknown as VisitPlan;

test('events are grouped by day and undated events are grouped at the end', () => {
  const view = toPlanView(plan([
    event('a', '2027-03-02', { value: 'CBC' }), event('b', '2027-03-09'), event('c', '2027-03-02', { value: 'LH' }),
    event('d', null), event('e', null),
  ]));
  assert.deepEqual(groupByDay(view.events).map((g) => [g.key, g.events.map((e) => e.id)]),
    [['2027-03-02', ['a', 'c']], ['2027-03-09', ['b']], ['undated', ['d', 'e']]]);
});

test('an exam name that needs review can be confirmed and clears the badge', () => {
  const source = plan([event('a', '2027-03-02', { value: 'CBC', review: true })]);
  const before = toPlanView(source).events[0];
  assert.equal(before.reviewCount, 1);
  assert.equal(before.examName?.review.needsReview, true);
  const after = toPlanView(source, { [editKey('p', 'a')]: { confirmed: ['exam_name'] } }).events[0];
  assert.equal(after.reviewCount, 0);
});
