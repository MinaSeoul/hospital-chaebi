import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import test from 'node:test';
import type { VisitPlan } from '../../../types/visitPlan';
import { applyDateEdits, instructionEditKey } from '../../plan/planEdits';
import { toPlanView } from '../../plan/viewModel';
import { candidate, withPreparationLinkReviews, type InstructionLinks } from '../../plan/preparationLinks';
import { buildReadContent } from '../../plan/readLines';
import { linkedPlanIds, linkedPreparationGroups } from '../linkedPreparations';
import { manualShareDraft, withPreparationReadiness } from '../scheduleShareMessage';

const target = candidate({ key: 'm:test', title: '검사', hospital: null, exam_name: '검사', date: '2026-12-10', time: null, confirmed: true });
function guide(): VisitPlan {
  return JSON.parse(readFileSync(resolve(process.cwd(), '../schema/examples/EX_PREPARATION_GUIDE_001_v1.json'), 'utf8'));
}

test('날짜 없는 안내도 내용을 확인할 수 있고 연결 상태와 원문은 보존한다', () => {
  const plan = guide();
  plan.instructions[0].review_reason = 'low_confidence';
  plan.instructions[0].review_details = { content: 'low_confidence', linking: 'unclear_event_link' };
  const original = structuredClone(plan);
  const edits = JSON.parse(JSON.stringify({ [instructionEditKey(plan.document_id)]: { confirmed: [`instruction:${plan.instructions[0].instruction_id}`] } }));
  const edited = applyDateEdits(plan, edits);
  assert.deepEqual(edited.events, []);
  assert.deepEqual(edited.instructions[0].review_details, { content: null, linking: 'unclear_event_link' });
  assert.equal(toPlanView(edited).linkableInstructions[0].review.kind, 'link');
  assert.deepEqual(plan, original);
  assert.equal(applyDateEdits({ ...plan, document_id: 'other' }, edits).instructions[0].needs_review, true);
});

test('공유는 연결한 안내를 모두 읽은 뒤 가능하며 불러오기 실패를 빈 목록으로 보지 않는다', () => {
  const draft = manualShareDraft({ id: 'm', title: '검사', dateKey: '2026-12-10', time: null, place: null, memo: null });
  assert.equal(withPreparationReadiness(draft, { loading: true, incomplete: false }).status, 'loading');
  assert.equal(withPreparationReadiness(draft, { loading: false, incomplete: true }).status, 'unavailable');
  assert.deepEqual(withPreparationReadiness(draft, { loading: false, incomplete: true, canRetry: false }), {
    status: 'unavailable', message: '연결한 안내문을 열 수 없어요. 보관함에서 안내문 상태를 확인한 뒤 공유해 주세요.',
  });
  assert.equal(withPreparationReadiness(draft, { loading: false, incomplete: false }), draft);
});

test('다른 일정으로 이동하면 이전 일정 안내를 사용하지 않고 해제한 연결도 제외한다', () => {
  const p = guide(); const iid = p.instructions[0].instruction_id;
  const links: InstructionLinks = { [p.document_id]: { [iid]: { target: target.key, revision: target.revision, mode: 'automatic' } } };
  assert.deepEqual(linkedPlanIds(target.key, {}, links), [p.document_id]);
  assert.deepEqual(linkedPlanIds('m:other', {}, links), []);
  assert.equal(linkedPreparationGroups(target.key, [p], {}, {}, links, [target])[0].instructions.length, 1);
  assert.deepEqual(linkedPreparationGroups('m:other', [p], {}, {}, links, [target]), []);
  assert.deepEqual(linkedPreparationGroups(target.key, [p], {}, {}, links, [{ ...target, revision: 'changed' }]), []);
  links[p.document_id][iid] = { target: null, revision: null, mode: 'manual' };
  assert.deepEqual(linkedPlanIds(target.key, {}, links), []);
});

test('연결 완료 뒤 홈과 상세에 쓸 확인 개수·안내 내용이 함께 갱신된다', () => {
  const plan = guide();
  plan.document.doc_type = 'mixed';
  plan.events = [{ event_id: 'exam', kind: 'exam', fields: {}, times: [] }];
  const view = toPlanView(plan);
  const c = { ...target, key: `d:${plan.document_id}:exam` };
  const links = { [plan.instructions[0].instruction_id]: { target: c.key, revision: null, mode: 'manual' as const } };
  const connected = withPreparationLinkReviews(view, links, [c]);
  assert.equal(connected.events[0].instructions.length, 1);
  assert.equal(connected.events[0].instructions[0].review.needsReview, false);
  assert.equal(connected.reviewCount, view.reviewCount - 1);
  assert.equal(withPreparationLinkReviews(connected, links, [c]).reviewCount, connected.reviewCount);
});

test('읽어주기에 다른 안내문의 준비를 포함하고 날짜·내용의 미확인 상태를 알린다', () => {
  const p = guide();
  p.events = [{ event_id: 'exam', kind: 'exam', fields: {}, times: [] }];
  const view = toPlanView(p);
  const instruction = view.linkableInstructions[0];
  const normal = buildReadContent(view, 'event:exam');
  const connected = buildReadContent(view, 'event:exam', [instruction, instruction]);
  assert.ok(connected.lines.length > normal.lines.length);
  assert.equal(connected.lines.filter(line => line.includes(instruction.text)).length, 1);
  view.events[0].dateReview.needsReview = true;
  assert.match(buildReadContent(view, 'event:exam').lines[0], /확인/);
});
