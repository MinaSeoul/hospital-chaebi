import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import test from 'node:test';
import type { VisitPlan } from '../../../types/visitPlan';
import { toPlanView } from '../viewModel';

function twoEventPlan(text: string, category: string, appliesTo: 'all' | 'first' | null, extra: object = {}): VisitPlan {
  const plan: VisitPlan = JSON.parse(readFileSync(resolve(process.cwd(), '../schema/examples/EX_NORMAL_001_v1_final_evidence_review.json'), 'utf8'));
  const ids = plan.events.map(event => event.event_id);
  plan.instructions = [{ ...plan.instructions[0], instruction_id: 'g1', category, text, condition: null, timing: null,
    needs_review: false, review_reason: null, review_details: undefined,
    applies_to: appliesTo === 'all' ? ids : appliesTo === 'first' ? [ids[0]] : null, ...extra } as VisitPlan['instructions'][number]];
  return plan;
}

const inEvents = (view: ReturnType<typeof toPlanView>) => view.events.flatMap(event => event.instructions.map(item => item.id));

test('모든 일정에 똑같이 붙은 병원 이용 안내는 일정별 안내가 아니라 참고 안내로 나온다', () => {
  const view = toPlanView(twoEventPlan('QR 코드로 예약이 가능합니다.', 'other', 'all'));
  assert.deepEqual(inEvents(view), []);
  assert.equal(view.unlinkedInstructions.length, 1);
  assert.equal(view.unlinkedInstructions[0].group, 'know');
  assert.equal(view.linkableInstructions.length, 0);
});

test('서버가 일정을 지정하지 않은 병원 이용 안내도 참고 안내로 나온다', () => {
  const view = toPlanView(twoEventPlan('QR 코드로 예약이 가능합니다.', 'arrival', null));
  assert.equal(view.unlinkedInstructions[0].group, 'know');
  assert.equal(view.linkableInstructions.length, 0);
});

test('일부 일정에만 붙었거나 시점이 있는 안내는 그 일정의 안내로 둔다', () => {
  const partial = toPlanView(twoEventPlan('QR 코드로 예약이 가능합니다.', 'other', 'first'));
  assert.deepEqual(inEvents(partial), ['g1']);
  const timed = toPlanView(twoEventPlan('검사 30분 전까지 접수해 주세요.', 'arrival', 'all'));
  assert.deepEqual(inEvents(timed).sort(), ['g1', 'g1']);
});

test('금식·준비물처럼 병원 이용 안내가 아닌 안내는 모든 일정에 붙어도 일정별 안내로 둔다', () => {
  for (const category of ['fasting', 'medication', 'bring', 'caution']) {
    const view = toPlanView(twoEventPlan('검사 전 안내입니다.', category, 'all'));
    assert.deepEqual(inEvents(view).sort(), ['g1', 'g1'], category);
  }
});
