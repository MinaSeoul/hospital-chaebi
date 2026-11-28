import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import test from 'node:test';
import type { VisitPlan } from '../../../types/visitPlan';
import { toPlanView } from '../viewModel';

const guide = JSON.parse(readFileSync(
  resolve(process.cwd(), '../schema/examples/EX_PREPARATION_GUIDE_001_v1.json'), 'utf8',
)) as VisitPlan;

test('준비 안내문은 일정 없이 연결되지 않은 안내와 원문으로 표시된다', () => {
  const view = toPlanView(guide);
  assert.equal(view.outOfScope, false);
  assert.equal(view.hospital, '가상병원');
  assert.equal(view.events.length, 0);
  assert.equal(view.unlinkedInstructions.length, 3);
  assert.equal(view.reviewCount, 3);
  assert.deepEqual(view.unlinkedInstructions.map((i) => i.text), guide.instructions.map((i) => i.text));
  for (const instruction of view.unlinkedInstructions) {
    assert.equal(instruction.review.needsReview, true);
    assert.equal(instruction.evidence.length, 1);
    assert.equal(instruction.evidence[0].text, instruction.text);
  }
});
