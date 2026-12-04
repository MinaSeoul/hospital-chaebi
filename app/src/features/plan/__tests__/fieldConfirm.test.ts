import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { ExtractionMeta, VisitPlan } from '../../../types/visitPlan';
import { applyDateEdits, editKey, mergeEventEdit, validateEventEdit } from '../planEdits';
import { toPlanView } from '../viewModel';

const review: ExtractionMeta = {
  confidence: null, status: 'needs_review', evidence_ids: ['ev1'], needs_review: true, review_reason: 'illegible',
};

function plan(): VisitPlan {
  return {
    schema_version: '1.1', document_id: 'p',
    document: { hospital: 'H', doc_type: 'exam_appointment', source_type: 'paper_photo', pages: [], completeness: 'complete', group_id: null },
    evidence: [], contacts: [],
    instructions: [{ ...review, instruction_id: 'i1', category: 'bring', text: '신분증 지참', applies_to: ['e1'], condition: null, timing: null }],
    events: [{
      event_id: 'e1', kind: 'exam',
      fields: {
        date: { ...review, value: '2026-12-03' },
        location: { ...review, value: '본관 2층', candidates: [{ value: '별관', raw_text: '별관', mark: 'checkbox', evidence_ids: [] }] },
        department: { ...review, value: '내과' },
      },
      times: [{ ...review, kind: 'appointment', start: '09:30', end: null }],
    }],
  } as VisitPlan;
}

const key = editKey('p', 'e1');

test('‘원문과 같아요’는 값을 그대로 두고 확인 필요만 없앤다', () => {
  const before = toPlanView(plan()).events[0];
  assert.equal(before.reviewCount > 0, true);
  const edited = applyDateEdits(plan(), { [key]: { confirmed: ['date', 'time:0', 'location', 'department', 'instruction:i1'] } });
  const event = toPlanView(edited).events[0];
  assert.equal(event.dateKey, '2026-12-03');
  assert.equal(event.dateReview.needsReview, false);
  assert.equal(event.times[0].review.needsReview, false);
  assert.equal(event.details.every(d => !d.review.needsReview), true);
  assert.equal(event.instructions[0].review.needsReview, false);
  assert.equal(event.reviewCount, 0);
  assert.deepEqual(edited.events[0].fields.date?.evidence_ids, ['ev1']);
});

test('확인한 항목은 후보를 다시 묻지 않는다', () => {
  assert.deepEqual(toPlanView(plan()).events[0].candidateGroups.map(g => g.id), ['location']);
  const edited = applyDateEdits(plan(), { [key]: { confirmed: ['location'] } });
  assert.deepEqual(toPlanView(edited).events[0].candidateGroups, []);
});

test('이미지로 확정된 최종 값에는 과거 판독 후보를 다시 고르게 하지 않는다', () => {
  const source = plan();
  source.events[0].fields.exam_name = {
    ...review, value: '검체검사', status: 'extracted', needs_review: false, review_reason: null,
    candidates: [{ value: '검시검사', raw_text: '검시검사', mark: 'printed', evidence_ids: [] }],
  };
  const view = toPlanView(source).events[0];
  assert.equal(view.title, '검체검사');
  assert.equal(view.candidateGroups.some(group => group.id === 'exam_name'), false);
  source.events[0].fields.exam_name.needs_review = true;
  source.events[0].fields.exam_name.status = 'needs_review';
  source.events[0].fields.exam_name.review_reason = 'conflict';
  assert.equal(toPlanView(source).events[0].candidateGroups.some(group => group.id === 'exam_name'), true);
});

test('진료과·검사명을 고친 값으로 바꾼다', () => {
  const edited = applyDateEdits(plan(), { [key]: { details: { department: '외과', exam_name: '복부 CT' } } });
  const event = toPlanView(edited).events[0];
  assert.equal(event.details.find(d => d.label === '진료과')?.text, '외과');
  assert.equal(event.title, '복부 CT');
});

test('확인 목록과 고친 항목은 앞의 기록에 합쳐진다', () => {
  const merged = mergeEventEdit({ confirmed: ['date'], details: { department: '외과' } }, { confirmed: ['date', 'time:0'], details: { exam_name: 'CT' } });
  assert.deepEqual(merged.confirmed, ['date', 'time:0']);
  assert.deepEqual(merged.details, { department: '외과', exam_name: 'CT' });
});

test('알 수 없는 항목을 고치려 하면 거절한다', () => {
  assert.throws(() => validateEventEdit({ details: { hospital: 'X' } as never }));
  assert.throws(() => validateEventEdit({ confirmed: [1] as never }));
});

test('문의처 원문을 개별 번호에 연결하고 확인·수정은 같은 안내문의 일정들이 공유한다', () => {
  const source = plan();
  source.events.push({ ...source.events[0], event_id: 'e2' });
  source.contacts = ['02-1111-1111', '02-2222-2222'].map((value, i) => ({
    ...review, label: '문의 전화', value, evidence_ids: [`phone-${i}`],
  }));
  source.evidence = source.contacts.map((contact, i) => ({
    id: contact.evidence_ids[0], text: `예약실 ${contact.value}`, page: i + 1, source: 'printed', bbox: null,
  }));
  const before = toPlanView(source);
  const [first, second] = before.contacts;
  assert.deepEqual(second.evidence.map(e => [e.text, e.page]), [['예약실 02-2222-2222', 2]]);
  const edits = { [second.key]: '02-2222-2223' };
  const corrected = toPlanView(source, {}, JSON.parse(JSON.stringify(edits)));
  assert.equal(corrected.contacts[1].value, '02-2222-2223');
  assert.equal(corrected.contacts[1].review.needsReview, false);
  assert.deepEqual(corrected.contacts[1].evidence, second.evidence);
  assert.deepEqual(corrected.contacts[0], first);
  assert.equal(corrected.reviewCount, before.reviewCount - 1);
  assert.equal(toPlanView(source, {}, { ...edits, [first.key]: first.value }).reviewCount, before.reviewCount - 2);
  assert.equal(source.contacts[1].value, '02-2222-2222');
});
