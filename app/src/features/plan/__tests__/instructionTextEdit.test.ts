import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import test from 'node:test';
import type { VisitPlan } from '../../../types/visitPlan';
import { applyDateEdits, canEditInstructionText, guessDateFromText, instructionEditKey, mergeEventEdit, validateEventEdit } from '../planEdits';
import { toPlanView } from '../viewModel';

function guide(): VisitPlan {
  return JSON.parse(readFileSync(resolve(process.cwd(), '../schema/examples/EX_PREPARATION_GUIDE_001_v1.json'), 'utf8'));
}

test('금식·복약·주의사항만 앱에서 고칠 수 없다', () => {
  for (const category of ['fasting', 'medication', 'caution']) assert.equal(canEditInstructionText(category), false);
  for (const category of ['bring', 'arrival', 'other', 'care']) assert.equal(canEditInstructionText(category), true);
});

test('고친 준비사항 문구는 화면에 쓰이고 확인 필요가 풀리며 원문은 그대로 남는다', () => {
  const plan = guide();
  plan.instructions = [{ ...plan.instructions[0], category: 'bring', text: '신분증과 진료카드를 챙겨 오세요',
    needs_review: true, review_reason: 'low_confidence', review_details: { content: 'low_confidence', linking: null } }];
  const original = structuredClone(plan);
  const id = plan.instructions[0].instruction_id;
  const edits = { [instructionEditKey(plan.document_id)]: { instructionTexts: { [id]: '  신분증을 꼭 챙겨 오세요  ' } } };
  const view = toPlanView(applyDateEdits(plan, edits));
  const item = [...view.unlinkedInstructions, ...view.events.flatMap(event => event.instructions)].find(i => i.id === id)!;
  assert.equal(item.text, '신분증을 꼭 챙겨 오세요');
  assert.equal(item.review.needsReview, false);
  assert.deepEqual(plan, original);
});

test('금식·복약 문구는 수정 기록이 있어도 바뀌지 않는다', () => {
  const plan = guide();
  plan.instructions = [{ ...plan.instructions[0], category: 'fasting', text: '검사 8시간 전부터 금식' }];
  const id = plan.instructions[0].instruction_id;
  const edits = { [instructionEditKey(plan.document_id)]: { instructionTexts: { [id]: '금식 안 해도 돼요' } } };
  assert.equal(applyDateEdits(plan, edits).instructions[0].text, '검사 8시간 전부터 금식');
});

test('고친 문구는 비어 있거나 너무 길면 저장할 수 없다', () => {
  assert.throws(() => validateEventEdit({ instructionTexts: { a: '   ' } }));
  assert.throws(() => validateEventEdit({ instructionTexts: { a: 'ㄱ'.repeat(501) } }));
  assert.doesNotThrow(() => validateEventEdit({ instructionTexts: { a: '신분증 지참' } }));
});

test('여러 번 고친 준비사항은 안내마다 합쳐 보관한다', () => {
  const merged = mergeEventEdit({ instructionTexts: { a: '하나' } }, { instructionTexts: { b: '둘' } });
  assert.deepEqual(merged.instructionTexts, { a: '하나', b: '둘' });
});

test('원문에 요일이 있으면 그 요일과 맞는 해의 날짜를 미리 고른다', () => {
  const today = new Date(2026, 11, 4); // 2026-12-04
  assert.equal(guessDateFromText('검사일 11월 24일(화) 오전 9시', today), '2026-11-24');
  assert.equal(guessDateFromText('11월 24일 화요일', today), '2026-11-24');
  assert.equal(guessDateFromText('11월 24일 (수)', today), '2027-11-24');
});

test('요일이 없거나 맞는 해가 없으면 지난 날짜는 다음 해로 짐작한다', () => {
  const today = new Date(2026, 11, 4);
  assert.equal(guessDateFromText('11월 24일 오전 9시', today), '2027-11-24');
  assert.equal(guessDateFromText('12월 20일', today), '2026-12-20');
  assert.equal(guessDateFromText('날짜 없음', today), null);
});
