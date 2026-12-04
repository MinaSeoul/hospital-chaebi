import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { ExtractionMeta, VisitPlan } from '../../../types/visitPlan';
import { patchFromCandidate } from '../candidatePatch';
import { applyDateEdits, editKey, mergeEventEdit } from '../planEdits';
import { toPlanView } from '../viewModel';

const meta: ExtractionMeta = {
  confidence: null, status: 'needs_review', evidence_ids: [], needs_review: true, review_reason: 'conflict',
};

function plan(): VisitPlan {
  return {
    schema_version: '1.1', document_id: 'p',
    document: {
      hospital: 'H', doc_type: 'exam_appointment', source_type: 'paper_photo',
      pages: [], completeness: 'complete', group_id: null,
    },
    evidence: [], instructions: [], contacts: [],
    events: [{
      event_id: 'e1', kind: 'exam',
      fields: {
        date: { ...meta, value: '2026-12-03', needs_review: false, review_reason: null, status: 'extracted' },
        location: { ...meta, value: null, candidates: [
          { value: '본관 2층', raw_text: '본관 2층', mark: 'checkbox', evidence_ids: [] },
          { value: '별관 1층', raw_text: '별관 1층', mark: 'checkbox', evidence_ids: [] },
        ] },
        department: { ...meta, value: null, candidates: [
          { value: '내과', raw_text: '내과', mark: 'handwritten', evidence_ids: [] },
          { value: '외과', raw_text: '외과', mark: 'printed', evidence_ids: [] },
        ] },
      },
      times: [{
        ...meta, kind: 'appointment', start: null, end: null, candidates: [
          { value: '09:30', raw_text: '오전 9시 30분', mark: 'crossed_out', evidence_ids: [] },
          { value: '10:30', raw_text: '10:30', mark: 'handwritten', evidence_ids: [] },
          { value: '25:99', raw_text: '?', mark: 'unknown', evidence_ids: [] },
        ],
      }],
    }],
  } as VisitPlan;
}

test('후보는 종류 이름과 함께 보이고, 올바른 값만 고를 수 있다', () => {
  const groups = toPlanView(plan()).events[0].candidateGroups;
  assert.deepEqual(groups.map((g) => g.id), ['time:0', 'location', 'department']);
  const time = groups[0];
  assert.equal(time.label, '예약 시간');
  assert.equal(time.candidates[0].text, '오전 9:30');
  assert.equal(time.candidates[0].markLabel, '지운 글씨');
  assert.equal(time.candidates[0].rawText, '오전 9시 30분');
  assert.equal(time.candidates[1].markLabel, '손글씨');
  assert.equal(time.candidates[2].selectable, false);
  assert.equal(time.candidates[2].value, null);
  assert.equal(groups[1].candidates[0].markLabel, '체크 표시');
});

test('값이 갈린 시각은 사용자가 고르기 전까지 일정 시작으로 쓰지 않는다', () => {
  assert.equal(toPlanView(plan()).events[0].startTime, null);
});

test('진료과·검사명 후보도 골라서 고친 값으로 저장한다', () => {
  const dept = toPlanView(plan()).events[0].candidateGroups.find((g) => g.id === 'department')!;
  assert.deepEqual(dept.pick, { kind: 'detail', key: 'department' });
  assert.deepEqual(patchFromCandidate(dept.pick, dept.candidates[0]), { details: { department: '내과' } });
});

test('고른 후보는 날짜·시간·장소 수정값으로 바뀌고 고른 뒤에는 후보가 사라진다', () => {
  const view = toPlanView(plan());
  const groups = view.events[0].candidateGroups;
  const time = groups[0];
  const patch = patchFromCandidate(time.pick, time.candidates[1]);
  assert.deepEqual(patch, { times: [{ index: 0, start: '10:30', end: null }] });
  assert.equal(patchFromCandidate(time.pick, time.candidates[2]), null);
  assert.deepEqual(patchFromCandidate(groups[1].pick, groups[1].candidates[1]), { location: '별관 1층' });

  const edits = { [editKey('p', 'e1')]: mergeEventEdit(undefined, patch!) };
  const after = toPlanView(applyDateEdits(plan(), edits)).events[0];
  assert.equal(after.startTime, '10:30');
  assert.equal(after.candidateGroups.some((g) => g.id === 'time:0'), false);
  assert.equal(after.candidateGroups.some((g) => g.id === 'location'), true);
});

test('날짜 후보는 읽기 쉬운 날짜로 보이고 날짜 수정값이 된다', () => {
  const p = plan();
  p.events[0].fields.date = { ...meta, value: null, candidates: [
    { value: '2026-12-10', raw_text: '12월 10일', mark: 'handwritten', evidence_ids: [] },
    { value: '2026-12-17', raw_text: '12월 17일', mark: 'handwritten', evidence_ids: [] },
  ] } as never;
  const group = toPlanView(p).events[0].candidateGroups.find((g) => g.id === 'date')!;
  assert.equal(group.candidates[0].text, '2026년 12월 10일 (목)');
  assert.deepEqual(patchFromCandidate(group.pick, group.candidates[0]), { dateKey: '2026-12-10' });
});

test('올바른 날짜 후보가 하나뿐이면 그 날짜를 일정 날짜로 쓰고 따로 묻지 않는다', () => {
  const p = plan();
  p.events[0].fields.date = { ...meta, value: null, candidates: [
    { value: '2026-12-10', raw_text: '12월 10일', mark: 'handwritten', evidence_ids: [] },
    { value: '2026-12-01', raw_text: '12월 1일', mark: 'crossed_out', evidence_ids: [] },
  ] } as never;
  const event = toPlanView(p).events[0];
  assert.equal(event.dateKey, '2026-12-10');
  assert.equal(event.dateReview.needsReview, false);
  assert.equal(event.candidateGroups.some((g) => g.id === 'date'), false);
});

test('일정 카드에 보이는 시작 시각과 값이 빈 다른 시각은 확인 개수와 후보에서 뺀다', () => {
  const p = plan();
  p.events[0].times = [
    { ...meta, kind: 'appointment', start: '09:30', end: null, needs_review: true, review_reason: 'handwritten' },
    { ...meta, kind: 'arrival', start: null, end: null, candidates: [
      { value: '09:00', raw_text: '9시', mark: 'handwritten', evidence_ids: [] },
    ] },
  ] as never;
  const event = toPlanView(p).events[0];
  assert.equal(event.startTime, '09:30');
  assert.equal(event.reviewCount, 2);
  assert.equal(event.candidateGroups.some((g) => g.id.startsWith('time:')), false);
});

test('같은 사유라도 근거 줄이 연결된 일정 값만 확인 필요에서 빠진다', () => {
  const p = plan();
  p.evidence = [{ id: 'ev1', page: 1, text: '12월 3일', source: 'printed', bbox: null }] as never;
  const date = p.events[0].fields.date!;
  const withEvidence = { ...date, needs_review: true, review_reason: 'insufficient_evidence', evidence_ids: ['ev1'] };
  p.events[0].fields.date = withEvidence as never;
  assert.equal(toPlanView(p).events[0].dateReview.needsReview, false);
  p.events[0].fields.date = { ...withEvidence, evidence_ids: [] } as never;
  assert.equal(toPlanView(p).events[0].dateReview.needsReview, true);
});

test('후보가 없으면 후보 목록이 비어 있다 (v1.0 결과와 같은 동작)', () => {
  const p = plan();
  delete p.events[0].fields.location!.candidates;
  delete p.events[0].fields.department!.candidates;
  delete p.events[0].times[0].candidates;
  assert.deepEqual(toPlanView(p).events[0].candidateGroups, []);
});
