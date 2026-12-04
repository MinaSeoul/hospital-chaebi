import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import test from 'node:test';
import type { VisitPlan } from '../../../types/visitPlan';
import { toReview } from '../reviewInfo';
import { linkedGuideInstructions, toPlanView } from '../viewModel';

function guide(): VisitPlan {
  return JSON.parse(readFileSync(resolve(process.cwd(), '../schema/examples/EX_PREPARATION_GUIDE_001_v1.json'), 'utf8'));
}

test('일정 선택과 내용 확인은 원인과 다음 행동을 구분한다', () => {
  const link = toReview({ needs_review: true, review_reason: 'unclear_event_link' });
  const content = toReview({ needs_review: true, review_reason: 'low_confidence' });
  assert.equal(link.kind, 'link');
  assert.equal(link.label, '일정 선택');
  assert.match(link.message!, /일정을 골라/);
  assert.equal(content.kind, 'content');
  assert.equal(content.label, '내용 확인');
  assert.match(content.message!, /사진과 같은지/);
});

test('형식·조건·판독 오류와 알 수 없는 사유를 내용 확인으로 유지한다', () => {
  for (const reason of ['incomplete', 'ambiguous', 'illegible', 'masked', 'cropped', 'conflict', 'invalid_format', 'insufficient_evidence', 'future_reason', null]) {
    const review = toReview({ needs_review: true, review_reason: reason });
    assert.equal(review.needsReview, true);
    assert.equal(review.kind, 'content');
    assert.ok(review.message);
  }
});

test('근거가 연결된 값은 충분히 확인하지 못했다는 사유만 있으면 묻지 않고, 근거가 없거나 다른 사유면 묻는다', () => {
  const item = { needs_review: true, review_reason: 'insufficient_evidence' };
  assert.equal(toReview(item, true).needsReview, false);
  assert.equal(toReview(item, false).needsReview, true);
  assert.equal(toReview(item).needsReview, true);
  assert.equal(toReview({ needs_review: true, review_reason: 'low_confidence' }, true).needsReview, true);
  assert.equal(toReview({ needs_review: true, review_reason: 'conflict' }, true).needsReview, true);
});

test('이미 확인한 값은 오래된 사유가 있어도 다시 경고하지 않는다', () => {
  assert.deepEqual(toReview({ needs_review: false, review_reason: 'low_confidence' }), {
    needsReview: false, kind: null, label: null, message: null,
  });
});

test('일정 연결 후에도 읽기 불확실성은 유지하고 서버 원문은 바꾸지 않는다', () => {
  const plan = guide();
  plan.instructions[1].review_reason = 'low_confidence';
  const original = structuredClone(plan);
  const view = toPlanView(plan);
  const linked = linkedGuideInstructions(view);
  assert.equal(linked.length, 3);
  assert.equal(linked[0].review.needsReview, false);
  assert.equal(linked[1].review.kind, 'content');
  assert.equal(linked[1].review.needsReview, true);
  assert.equal(view.linkableInstructions[0].review.kind, 'link');
  assert.deepEqual(plan, original);
});

test('수납·운영시간·생활 안내는 일정 선택을 강요하지 않는다', () => {
  const plan = guide();
  plan.document.doc_type = 'care_guide';
  plan.instructions = plan.instructions.slice(0, 2).map((i, index) => ({
    ...i, category: index ? 'care' : 'other', text: index ? '상처를 깨끗하게 유지하세요' : '접수창구 평일 08:30~17:30',
    needs_review: index === 1, review_reason: index ? 'low_confidence' : null,
    status: index ? 'needs_review' : 'extracted',
  }));
  const view = toPlanView(plan);
  assert.equal(view.linkableInstructions.length, 1);
  assert.equal(view.linkableInstructions[0].id, plan.instructions[1].instruction_id);
  assert.equal(view.unlinkedInstructions[0].group, 'know');
  assert.ok(view.linkableInstructions.every(i => i.review.kind !== 'link'));
  assert.equal(view.unlinkedInstructions.length, 2);
  assert.equal(view.unlinkedInstructions[1].review.kind, 'content');
});

test('원문에 명시된 복수 일정 연결을 보존하며 다른 일정에 퍼뜨리지 않는다', () => {
  const plan = guide();
  plan.document.doc_type = 'mixed';
  plan.events = ['a', 'b', 'c'].map(event_id => ({ event_id, kind: 'exam', fields: {}, times: [] }));
  plan.instructions = [{ ...plan.instructions[0], applies_to: ['a', 'b'], needs_review: false, review_reason: null, status: 'extracted' }];
  const view = toPlanView(plan);
  assert.deepEqual(view.events.map(e => e.instructions.length), [1, 1, 0]);
  assert.deepEqual(view.linkableInstructions[0].originalTargetKeys, [`d:${plan.document_id}:a`, `d:${plan.document_id}:b`]);
});

test('참고 안내는 일정 선택 개수에서 제외하고 실제 내용 확인과 원문은 유지한다', () => {
  const plan = guide();
  plan.instructions = [{ ...plan.instructions[0], category: 'other', text: '접수창구 평일 08:30~17:30',
    condition: null, timing: null, applies_to: null, needs_review: true, status: 'needs_review',
    review_reason: 'unclear_event_link', review_details: { content: null, linking: 'unclear_event_link' } }];
  const before = structuredClone(plan);
  const view = toPlanView(plan);
  assert.equal(view.linkableInstructions.length, 0);
  assert.equal(view.unlinkedInstructions[0].group, 'know');
  assert.equal(view.unlinkedInstructions[0].review.needsReview, false);
  assert.equal(view.reviewCount, 0);
  assert.deepEqual(plan, before);

  plan.instructions[0].review_details = { content: 'illegible', linking: 'unclear_event_link' };
  plan.instructions[0].review_reason = 'illegible';
  const unreadable = toPlanView(plan);
  assert.equal(unreadable.reviewCount, 1);
  assert.equal(unreadable.unlinkedInstructions[0].review.kind, 'content');
  assert.equal(unreadable.unlinkedInstructions[0].linkReview?.needsReview, false);
  assert.equal(unreadable.unlinkedInstructions[0].text, plan.instructions[0].text);
});

test('연결이 불명확한 후보는 확정 준비사항으로 표시하지 않는다', () => {
  const plan = guide();
  plan.events = [{ event_id: 'a', kind: 'exam', fields: {}, times: [] }];
  plan.instructions[0].applies_to = ['a'];
  const view = toPlanView(plan);
  assert.equal(view.events[0].instructions.length, 0);
  assert.equal(view.linkableInstructions.length, 3);
});

test('정확한 문자열이어도 낮은 인식 점수 경고는 화면에서 임의로 해제하지 않는다', () => {
  const plan = guide();
  plan.events = [{ event_id: 'a', kind: 'next_visit', times: [], fields: {
    location: { value: '2층 비뇨의학과 외래', confidence: null, status: 'needs_review',
      needs_review: true, review_reason: 'low_confidence', evidence_ids: [] },
  } }];
  const place = toPlanView(plan).events[0].details.find(field => field.key === 'location')!;
  assert.equal(place.text, '2층 비뇨의학과 외래');
  assert.equal(place.review.kind, 'content');
  assert.equal(place.review.needsReview, true);
});
