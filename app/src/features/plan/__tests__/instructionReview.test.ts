import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import test from 'node:test';
import type { VisitPlan } from '../../../types/visitPlan';
import { instructionReviews, resolveInstructionLink } from '../instructionReview';
import { candidate, withPreparationLinkReviews } from '../preparationLinks';
import { linkedGuideInstructions, toPlanView } from '../viewModel';
import { applyDateEdits, editKey } from '../planEdits';

function guide(): VisitPlan {
  return JSON.parse(readFileSync(resolve(process.cwd(), '../schema/examples/EX_PREPARATION_GUIDE_001_v1.json'), 'utf8'));
}

test('내용과 연결 상태 네 조합이 서로의 확인 요청을 덮어쓰지 않는다', () => {
  for (const content of [null, 'low_confidence']) for (const linking of [null, 'unclear_event_link']) {
    const item = { ...guide().instructions[0], needs_review: !!(content || linking),
      review_reason: content || linking, review_details: { content, linking } };
    const result = instructionReviews(item);
    assert.equal(result.contentReview.needsReview, !!content);
    assert.equal(result.linkReview.needsReview, !!linking);
    assert.equal(result.review.needsReview, !!(content || linking));
    if (content && linking) assert.equal(result.review.label, '내용 확인 · 일정 선택');
    const connected = resolveInstructionLink(result);
    assert.equal(connected.review.needsReview, !!content);
    assert.equal(connected.linkReview?.needsReview, false);
    assert.equal(result.linkReview.needsReview, !!linking);
  }
});

test('기존 저장 결과도 일정 선택만 해제하고 내용 확인은 유지한다', () => {
  for (const reason of ['unclear_event_link', 'low_confidence', 'insufficient_evidence']) {
    const item = { ...guide().instructions[0], review_reason: reason };
    const linked = resolveInstructionLink(instructionReviews(item));
    assert.equal(linked.review.needsReview, reason !== 'unclear_event_link');
  }
});

test('내용과 연결 모두 미정인 안내를 연결해도 본문·조건·내용 확인은 보존된다', () => {
  const plan = guide();
  plan.instructions = [{ ...plan.instructions[0], condition: '해당 검사를 받는 경우',
    review_reason: 'insufficient_evidence',
    review_details: { content: 'insufficient_evidence', linking: 'unclear_event_link' } }];
  const original = structuredClone(plan);
  const view = toPlanView(plan);
  const target = candidate({ key: 'm:exam', title: '검사', hospital: null, exam_name: '검사',
    date: '2026-12-10', time: null, confirmed: true });
  for (const mode of ['automatic', 'manual'] as const) {
    const links = JSON.parse(JSON.stringify({ [plan.instructions[0].instruction_id]: {
      targets: [{ key: target.key, revision: target.revision }], mode } }));
    const connected = withPreparationLinkReviews(view, links, [target]);
    const item = connected.linkableInstructions[0];
    assert.equal(item.review.kind, 'content');
    assert.equal(item.review.needsReview, true);
    assert.equal(item.linkReview?.needsReview, false);
    assert.equal(connected.reviewCount, view.reviewCount);
    assert.equal(item.text, plan.instructions[0].text);
    assert.equal(item.condition, plan.instructions[0].condition);
    assert.equal(linkedGuideInstructions(connected)[0].review.kind, 'content');
  }
  assert.deepEqual(plan, original);
});

test('연결만 미정이면 사진 대조 없이 일정 선택으로 완료된다', () => {
  const plan = guide();
  plan.instructions = [{ ...plan.instructions[0], review_details: { content: null, linking: 'unclear_event_link' } }];
  const view = toPlanView(plan);
  const target = candidate({ key: 'm:exam', title: '검사', hospital: null, exam_name: '검사',
    date: '2026-12-10', time: null, confirmed: true });
  const connected = withPreparationLinkReviews(view, {
    [plan.instructions[0].instruction_id]: { target: target.key, revision: null, mode: 'manual' },
  }, [target]);
  assert.equal(connected.linkableInstructions[0].review.needsReview, false);
  assert.equal(connected.reviewCount, view.reviewCount - 1);
  assert.equal(view.linkableInstructions[0].contentReview?.needsReview, false);
});

test('원문과 같아요 확인을 저장하면 내용만 완료하고 일정 선택은 남긴다', () => {
  for (const linking of [null, 'unclear_event_link']) {
    const plan = guide();
    plan.events = [{ event_id: 'exam', kind: 'exam', fields: {}, times: [] }];
    plan.instructions = [{ ...plan.instructions[0], review_reason: 'low_confidence',
      review_details: { content: 'low_confidence', linking } }];
    const before = structuredClone(plan);
    const edits = JSON.parse(JSON.stringify({ [editKey(plan.document_id, 'exam')]: {
      confirmed: [`instruction:${plan.instructions[0].instruction_id}`],
    } }));
    const edited = applyDateEdits(plan, edits);
    assert.equal(instructionReviews(edited.instructions[0]).contentReview.needsReview, false);
    assert.equal(instructionReviews(edited.instructions[0]).linkReview.needsReview, !!linking);
    assert.equal(resolveInstructionLink(instructionReviews(edited.instructions[0])).review.needsReview, false);
    assert.equal(edited.instructions[0].text, before.instructions[0].text);
    assert.deepEqual(plan, before);
  }
});
