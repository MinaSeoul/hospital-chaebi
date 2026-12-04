import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { VisitPlan } from '../../../types/visitPlan';
import { evidenceFocus, evidenceHighlightRect } from '../evidenceImage';
import { instructionPresentation } from '../conditionText';
import { toPlanView } from '../viewModel';

function plan(): VisitPlan {
  return JSON.parse(readFileSync(resolve(process.cwd(), '../schema/examples/EX_PREPARATION_GUIDE_001_v1.json'), 'utf8'));
}

test('근거 전체를 포함해 확대하며 좌표가 없으면 전체 사진을 표시한다', () => {
  for (const size of [[1600, 2400], [2400, 1600]]) {
    for (const box of [[.1,.1,.3,.15], [.8,.85,.95,.93], [.1,.1,.9,.9]] as [number, number, number, number][]) {
      const focus = evidenceFocus([box], size[0], size[1], 360, 420);
      const r = evidenceHighlightRect(box, size[0], size[1], 360, 420)!;
      assert.ok(focus.scale >= 1 && focus.scale <= 4);
      const x = (r.left - 180) * focus.scale + 180 + focus.x;
      const y = (r.top - 210) * focus.scale + 210 + focus.y;
      assert.ok(x >= 0 && y >= 0 && x + r.width * focus.scale <= 360 && y + r.height * focus.scale <= 420);
    }
  }
  assert.deepEqual(evidenceFocus([null], 1600, 2400, 360, 420), {scale:1,x:0,y:0});
  assert.equal(evidenceFocus([[.1,.1,.9,.9]], 0, 0, 0, 420).scale, 1);
});

test('조건과 시각이 섞인 칩은 반복하지 않고 본문 전체에 남긴다', () => {
  const shown = instructionPresentation('☆ 조영제 검사\n금식 6시간(8시 이후 금식)', '조영제 검사\n8시 이후');
  assert.equal(shown.condition, null);
  assert.equal(shown.text, '조영제 검사 금식 6시간(8시 이후 금식)');
  assert.deepEqual(instructionPresentation('☆ 조영제 검사\n금식 6시간', '조영제 검사'),
    {condition:'조영제 검사', text:'금식 6시간'});
  assert.ok(instructionPresentation('금식하세요. 단, 물은 가능합니다.', '당뇨환자').condition);
});

test('조건부 금식 면제는 조건과 다른 검사 확인 문장을 보존해 참고 구간에 표시한다', () => {
  const p = plan();
  const text = '1) 이 검사만 예약된 경우에는 별도 금식이 필요하지 않습니다. 같은 날 다른 검사가 있으면 해당 검사\n안내를 확인해 주세요.';
  p.instructions = [{...p.instructions[0], category:'fasting', text, condition:'이 검사만 예약된 경우에는\n같은 날 다른 검사가 있으면',
    status:'extracted', needs_review:false, review_reason:null, applies_to:null}];
  const item = toPlanView(p).unlinkedInstructions[0];
  assert.equal(item.important, false);
  assert.equal(item.group, 'know');
  assert.equal(item.text, text);
  p.instructions[0].text += ' 내시경은 6시간 금식하세요.';
  assert.equal(toPlanView(p).unlinkedInstructions[0].important, true);
  p.instructions[0].text = text;
  p.instructions[0].needs_review = true;
  assert.equal(toPlanView(p).unlinkedInstructions[0].important, true);
});

test('검사 후 관리 안내는 약·주의 분류가 있어도 일정 선택을 요구하지 않는다', () => {
  const p = plan(); p.document.doc_type = 'care_guide'; p.events = [];
  p.instructions = ['medication','caution','care'].map((category, i) => ({...p.instructions[0],
    instruction_id:`i${i}`, category, status:'extracted', needs_review:false, review_reason:null, applies_to:null}));
  const before = structuredClone(p), view = toPlanView(p);
  assert.equal(view.linkableInstructions.length, 3);
  assert.ok(view.linkableInstructions.every(i => i.review.kind !== 'link'));
  assert.equal(view.unlinkedInstructions.length, 3);
  assert.equal(view.events.length, 0);
  assert.deepEqual(p, before);
  p.document.doc_type = 'preparation_guide';
  assert.ok(toPlanView(p).linkableInstructions.length);
});

test('문장이 이어지다 잘린 조건 조각은 칩으로 떼지 않고 본문을 그대로 보여 준다', () => {
  const text = '모바일 세브란스 가입자로 수납대기 없이 바로 진료/검사 접수 가능합니다.';
  assert.deepEqual(instructionPresentation(text, '모바일 세브란스 가입자로'), { text, condition: null });
  assert.equal(instructionPresentation('당뇨약 복용 중인 경우 금식하세요', '당뇨약 복용 중인 경우').condition, '당뇨약 복용 중인 경우');
});
