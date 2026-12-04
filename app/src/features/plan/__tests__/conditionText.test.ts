import assert from 'node:assert/strict';
import { test } from 'node:test';
import { conditionLabel, instructionPresentation, withoutLeadingCondition } from '../conditionText';

test('condition labels drop trailing particles but keep the target', () => {
  assert.equal(conditionLabel('당뇨환자의 경우'), '당뇨환자');
  assert.equal(conditionLabel('당뇨환자의 경우에는,'), '당뇨환자');
  assert.equal(conditionLabel('천식이 있으신 분은'), '천식이 있으신 분');
  assert.equal(conditionLabel('항응고제를 드시는 분께서는'), '항응고제를 드시는 분');
  assert.equal(conditionLabel('인슐린을 맞는 경우에는'), '인슐린을 맞는 경우');
  assert.equal(conditionLabel('■ 조영제\n부작용이 있었던 분'), '조영제부작용이 있었던 분');
});

test('a condition label never becomes empty', () => {
  assert.equal(conditionLabel('의 경우'), '의 경우');
});

test('the condition is removed from the start of the text only when it matches exactly', () => {
  assert.equal(withoutLeadingCondition('당뇨환자의 경우 검사 당일 아침 약을 드시지 마세요.', '당뇨환자의 경우'), '검사 당일 아침 약을 드시지 마세요.');
  assert.equal(withoutLeadingCondition('천식이 있으신 분은, 미리 알려 주세요.', '천식이 있으신 분은'), '미리 알려 주세요.');
  assert.equal(withoutLeadingCondition('검사 전 당뇨환자의 경우 약을 드시지 마세요.', '당뇨환자의 경우'), '검사 전 당뇨환자의 경우 약을 드시지 마세요.');
  assert.equal(withoutLeadingCondition('당뇨환자의 경우에는 약을 드시지 마세요.', '당뇨환자의 경우'), '당뇨환자의 경우에는 약을 드시지 마세요.');
  assert.equal(withoutLeadingCondition('당뇨환자의 경우', '당뇨환자의 경우'), '당뇨환자의 경우');
  assert.equal(withoutLeadingCondition('물을 드세요.', null), '물을 드세요.');
});

test('여러 줄 안내는 둘째 줄의 목록 기호도 문장 가운데에 남기지 않는다', () => {
  const view = instructionPresentation('✔ 드시던 약,\n√ 수저, 슬리퍼를 가져오세요.', '입원 시\n☞ 준비사항');
  assert.equal(view.text.includes('√'), false);
  assert.equal(view.text.includes('✔'), false);
  assert.equal(view.condition?.includes('☞') ?? false, false);
  assert.equal(instructionPresentation('응급실 → 원무과로 가세요.', null).text, '응급실 → 원무과로 가세요.');
});
