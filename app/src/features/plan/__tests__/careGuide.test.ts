import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import test from 'node:test';
import type { VisitPlan } from '../../../types/visitPlan';
import { toPlanView } from '../viewModel';

const example = JSON.parse(readFileSync(
  resolve(process.cwd(), '../schema/examples/EX_CARE_GUIDE_001_v1.json'), 'utf8',
)) as VisitPlan;

test('생활 안내는 일정 없이 보존하고 연결 누락 경고를 붙이지 않는다', () => {
  const view = toPlanView(example);
  assert.equal(view.outOfScope, false);
  assert.equal(view.events.length, 0);
  assert.equal(view.reviewCount, 0);
  assert.deepEqual(view.unlinkedInstructions.map(i => i.text), example.instructions.map(i => i.text));
  assert.ok(view.unlinkedInstructions.every(i => i.categoryLabel === '생활 안내'));
  assert.equal(view.unlinkedInstructions[2].condition, '상처가 젖은 경우');
  assert.ok(view.unlinkedInstructions.every(i => i.evidence.length > 0));
});

test('생활 안내의 원문 불확실성과 선택 표시 근거를 유지한다', () => {
  const plan = structuredClone(example);
  plan.instructions[0].needs_review = true;
  plan.instructions[0].status = 'needs_review';
  plan.instructions[0].review_reason = 'insufficient_evidence';
  const view = toPlanView(plan);
  assert.equal(view.reviewCount, 1);
  assert.ok(view.unlinkedInstructions[0].review.needsReview);
  assert.ok(view.unlinkedInstructions[0].evidence.some(e => e.sourceLabel === '체크 표시'));
});
