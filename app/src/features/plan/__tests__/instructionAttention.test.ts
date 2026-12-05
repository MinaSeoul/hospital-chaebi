import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import test from 'node:test';
import type { VisitPlan } from '../../../types/visitPlan';
import { toPlanView } from '../viewModel';
import { isChecklistTask, needsInstructionAction } from '../instructionAttention';
import { buildReadContent } from '../readLines';
import { stripListMarks } from '../tidyText';

function plan(text = '셔틀버스 이용안내 : https://example.invalid/broken') : VisitPlan {
  const value: VisitPlan = JSON.parse(readFileSync(resolve(process.cwd(), '../schema/examples/EX_PREPARATION_GUIDE_001_v1.json'), 'utf8'));
  value.document.doc_type = 'preparation_guide';
  value.instructions = [{ ...value.instructions[0], instruction_id: 'info', category: 'other',
    text, condition: null, applies_to: null, timing: null, needs_review: true,
    review_reason: 'conflict', evidence_ids: ['info-source'] }];
  value.contacts = [];
  value.evidence = [{ id: 'info-source', page: 1, text, source: 'printed', bbox: [.1,.1,.9,.2] }];
  return value;
}

test('버스·주차 안내는 정답으로 승인하지 않고 참고 안내로 남긴다', () => {
  for (const text of ['셔틀버스 이용안내 : https://example.invalid', '마을버스 이용안내', '주차장 이용 안내', '와이파이 비밀번호 안내']) {
    const original = plan(text), before = structuredClone(original);
    const view = toPlanView(original), item = view.unlinkedInstructions[0];
    assert.ok(item.referenceTitle);
    assert.equal(item.review.needsReview, true);
    assert.equal(needsInstructionAction(item), false);
    assert.equal(view.reviewCount, 0);
    assert.equal(view.linkableInstructions.length, 0);
    assert.deepEqual(original, before);
    assert.equal(item.evidence[0].text, text);
  }
});

test('분류가 other여도 중요한 준비·시간·조건이 섞이면 확인을 유지한다', () => {
  for (const suffix of [' 검사 전 금식하세요', ' 예약 30분 전 도착', ' 수술 당일 주차 불가', ' 반드시 이용하세요', ' 오전 09:00까지 오세요']) {
    const view = toPlanView(plan('셔틀버스 이용안내'+suffix));
    assert.equal(view.unlinkedInstructions[0].referenceTitle, null);
    assert.equal(view.reviewCount, 1);
  }
  const value = plan();value.instructions[0].category = 'medication';
  assert.equal(toPlanView(value).unlinkedInstructions[0].referenceTitle, null);
});

test('원문이 없거나 손글씨·다른 내용이면 참고 안내로 낮추지 않는다', () => {
  for (const mutation of [(v: VisitPlan) => {v.evidence=[];},
    (v: VisitPlan) => {v.evidence[0].source='handwritten';},
    (v: VisitPlan) => {v.evidence[0].text='물을 마시지 마세요';},
    (v: VisitPlan) => {v.instructions[0].condition='해당하는 경우';}]) {
    const value = plan();mutation(value);
    assert.equal(toPlanView(value).unlinkedInstructions[0].referenceTitle, null);
  }
});

test('일정에 붙은 참고 안내도 확인 개수에 중복 집계하지 않는다', () => {
  const value=plan();value.document.doc_type='mixed';
  value.events=[{event_id:'a',kind:'exam',fields:{},times:[]},{event_id:'b',kind:'exam',fields:{},times:[]}];
  value.instructions[0].applies_to=['a','b'];
  const view=toPlanView(value);
  assert.equal(view.reviewCount,2); // Each appointment still needs its missing date.
  assert.deepEqual(view.events.map(e=>e.reviewCount),[1,1]);
  assert.ok(view.events.every(e=>e.instructions[0].referenceTitle));
});

test('읽어주기는 불확실한 참고 링크를 읽거나 재확인을 요구하지 않는다', () => {
  const lines=buildReadContent(toPlanView(plan()),'all').lines;
  assert.deepEqual(lines,['셔틀버스 이용 안내는 안내문 사진에서 볼 수 있어요.']);
  assert.ok(!lines.join(' ').includes('https'));
});

test('연결 전 준비 안내도 읽기 경고와 조건을 유지하고 같은 조건을 두 번 읽지 않는다', () => {
  const value=plan('오전 검사인 경우 물을 마시지 마세요.');
  value.instructions[0].category='fasting';value.instructions[0].condition='오전 검사인 경우';
  value.instructions[0].review_reason='low_confidence';
  const lines=buildReadContent(toPlanView(value),'all').lines;
  assert.match(lines[0],/확인/);
  assert.equal(lines[1],value.instructions[0].text);
});

test('검사명 경고도 확인 화면에서 수정할 수 있는 필드로 보존한다', () => {
  const value=plan();
  value.events=[{event_id:'a',kind:'exam',times:[],fields:{exam_name:{value:'복부 초음파',confidence:null,
    status:'ambiguous',needs_review:true,review_reason:'illegible',evidence_ids:['info-source']}}}];
  assert.equal(toPlanView(value).events[0].examName?.review.needsReview,true);
});

function fastingPlan(text: string): VisitPlan {
  const value = plan(text);
  Object.assign(value.instructions[0], { category: 'fasting', status: 'extracted',
    needs_review: false, review_reason: null });
  return value;
}

test('명시적인 금식 불필요 안내는 내용·근거·읽어주기를 보존하고 체크에서 제외한다', () => {
  for (const text of ['금식 불필요', '금식은 불필요합니다.', '금식이 필요하지 않습니다.', '금식 필요 없음',
    '■ 별도의 금식은 필요하지 않습니다.', '1) 별도 금식 필요 없음']) {
    const value = fastingPlan(text), before = structuredClone(value);
    const view = toPlanView(value), item = view.unlinkedInstructions[0];
    assert.equal(item.informational, true);
    assert.equal(item.important, false);
    assert.equal(isChecklistTask(item), false);
    assert.equal(item.text, text);
    assert.equal(item.evidence[0].text, text);
    // 읽어주기는 내용을 그대로 읽되 줄 앞 목록 기호(■ 등)는 소리 내 읽지 않는다.
    assert.ok(buildReadContent(view, 'all').lines.includes(stripListMarks(text)));
    assert.deepEqual(value, before);
  }
});

test('금식 면제에 조건·다른 행동·불확실성이 있거나 표의 단편이면 그대로 표시한다', () => {
  for (const text of ['불필요', '금', '금식 불필요 시 병원 문의', '금식 불필요. 물은 마시지 마세요.',
    '금식은 필요합니다.', '혈액검사는 금식 불필요, 내시경은 금식 필요']) {
    const item = toPlanView(fastingPlan(text)).unlinkedInstructions[0];
    assert.equal(item.informational, false, text);
    assert.equal(isChecklistTask(item), true, text);
    assert.equal(item.important, true, text);
  }
  for (const change of [{ condition: '오후 검사인 경우' }, { needs_review: true, review_reason: 'low_confidence' },
    { status: 'ambiguous' }, { category: 'medication' },
    { timing: { event_id: 'a', time_kind: 'appointment', reference: 'start', offset_minutes: -120 } }]) {
    const value = fastingPlan('금식 불필요');
    Object.assign(value.instructions[0], change);
    assert.equal(toPlanView(value).unlinkedInstructions[0].informational, false);
  }
});

test('금식 불필요 안내의 일정 연결 대상은 그대로 유지한다', () => {
  const value = fastingPlan('금식 불필요');
  value.events = [{ event_id: 'a', kind: 'exam', fields: {}, times: [] },
    { event_id: 'b', kind: 'exam', fields: {}, times: [] }];
  value.instructions[0].applies_to = ['a'];
  const view = toPlanView(value);
  assert.equal(view.events[0].instructions[0].informational, true);
  assert.equal(view.events[1].instructions.length, 0);
  assert.equal(view.linkableInstructions.length, 1);
});
