import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import test from 'node:test';
import type { VisitPlan } from '../../../types/visitPlan';
import { toPlanView } from '../viewModel';

function example(): VisitPlan {
  return JSON.parse(readFileSync(resolve(process.cwd(),
    '../schema/examples/EX_NORMAL_001_v1_final_evidence_review.json'), 'utf8')) as VisitPlan;
}

test('이전 응답에 날짜 필드가 없어도 확인 필요에 포함한다', () => {
  const plan = example();
  const before = toPlanView(plan);
  const date = plan.events[0].fields.date!;
  const wasReview = date.needs_review ? 1 : 0;
  delete plan.events[0].fields.date;
  const after = toPlanView(plan);
  const event = after.events.find(e => e.id === plan.events[0].event_id)!;
  assert.equal(event.dateKey, null);
  assert.equal(event.dateReview.needsReview, true);
  assert.ok(event.dateReview.message);
  assert.equal(after.reviewCount, before.reviewCount - wasReview + 1);
});

test('잘못된 날짜가 정상으로 표시된 응답도 날짜 확인이 필요하다', () => {
  const plan = example();
  const date = plan.events[0].fields.date!;
  date.value = '2026-02-30';
  date.needs_review = false;
  date.review_reason = null;
  const event = toPlanView(plan).events.find(e => e.id === plan.events[0].event_id)!;
  assert.equal(event.dateKey, null);
  assert.equal(event.dateReview.needsReview, true);
});

test('날짜가 가려진 이유와 정상 날짜는 유지한다', () => {
  const plan = example();
  const date = plan.events[0].fields.date!;
  date.value = null;
  date.needs_review = true;
  date.review_reason = 'masked';
  let event = toPlanView(plan).events.find(e => e.id === plan.events[0].event_id)!;
  assert.ok(event.dateReview.message?.includes('가려'));
  date.value = '2026-12-01';
  date.needs_review = false;
  date.review_reason = null;
  event = toPlanView(plan).events.find(e => e.id === plan.events[0].event_id)!;
  assert.equal(event.dateKey, '2026-12-01');
  assert.equal(event.dateReview.needsReview, false);
});
