import assert from 'node:assert/strict';
import { test } from 'node:test';
import { conditionLabel, instructionPresentation, leadingWhen, withoutLeadingCondition } from '../conditionText';

test('condition labels drop trailing particles but keep the target', () => {
  assert.equal(conditionLabel('당뇨환자의 경우'), '당뇨환자');
  assert.equal(conditionLabel('당뇨환자의 경우에는,'), '당뇨환자');
  assert.equal(conditionLabel('천식이 있으신 분은'), '천식이 있으신 분');
  assert.equal(conditionLabel('항응고제를 드시는 분께서는'), '항응고제를 드시는 분');
  assert.equal(conditionLabel('인슐린을 맞는 경우에는'), '인슐린을 맞는 경우');
  assert.equal(conditionLabel('■ 조영제\n부작용이 있었던 분'), '조영제 부작용이 있었던 분');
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

test('보호자 출입기준처럼 목록 전체가 조건으로 온 경우 칩 없이 본문만 보여 준다', () => {
  const text = '보호자 출입기준\n병동 환자 면회 전면 금지\n(보호자 1명만 허용)\n24시간 이내 신속항원검사 음성 확인 후 보호자1인 허용\n☆ 소아환자, 고령(65세 이상) 환자\n☆ 거동불가능 환자 보호자\n(휠체어, 목발사용, 양손수술)\n☆ 의사소통이 불가능한 외국인의 통역사';
  const condition = '(보호자 1명만 허용)\n24시간 이내 신속항원검사 음성 확인 후 보호자1인 허용\n☆ 소아환자, 고령(65세 이상) 환자\n☆ 거동불가능 환자 보호자\n(휠체어, 목발사용, 양손수술)\n☆ 의사소통이 불가능한 외국인의 통역사';
  const view = instructionPresentation(text, condition);
  assert.equal(view.condition, null);
  assert.ok(view.text.includes('의사소통이 불가능한 외국인의 통역사'));
  assert.equal(view.text.includes('☆'), false);
});

test('조건 줄의 목록 기호를 지운 뒤 본문과 같으면 칩으로 다시 보여 주지 않는다', () => {
  assert.equal(instructionPresentation('금식하세요. ☆ 당뇨환자는 약을 드시지 마세요.', '☆ 당뇨환자는').condition, null);
});

test('대상·상황을 좁히는 짧은 조건은 칩으로 보여 준다', () => {
  for (const condition of ['당뇨약 복용 중단이 어려운 분은', '임신 중이시거나 임신 가능성이 있는 경우는',
    '조영제 부작용 등의 과거력이 있으시면', '1-16세 이하의 소아인 경우', '천식 환자', '타 병원 처방인 경우']) {
    assert.ok(instructionPresentation('검사 전에 의료진에게 알려 주세요.', condition).condition, condition);
  }
});

test('예외 문장, 약 이름 주어, 사정 표현, 합쳐진 조건은 칩으로 떼지 않는다', () => {
  const text = '검사 전에 의료진에게 알려 주세요.';
  for (const condition of ['소량의 물은 섭취하셔도 됩니다.', '물은 조금 드셔도 됩니다.',
    '메트폴민 성분 포함 당뇨약', '그 외 평소 드시던 약은', '베타차단제 등 심박수에 영향을 주는 약은',
    '검사실 상황에 따라', '진료 및 검사 상황에 따라', '수술 당일 금식이라도',
    '검사일정 변경을 원하시는 고객께서는\n수납하지 않으신 고객께서는', '당뇨 환자 / 천식 환자']) {
    assert.deepEqual(instructionPresentation(text, condition), { text, condition: null }, condition);
  }
  assert.ok(instructionPresentation(text, '오전 예약').condition);
});

test('문장 앞머리의 때·날짜만 원문 그대로 떼어 낸다', () => {
  const text = '수술 전날 (12 월 3 일 목요일) 금식 시작 시간은 담당간호사의 안내에 따르세요.';
  const head = leadingWhen(text);
  assert.deepEqual(head, { when: '수술 전날 (12 월 3 일 목요일)', rest: '금식 시작 시간은 담당간호사의 안내에 따르세요.' });
  assert.equal(`${head?.when} ${head?.rest}`, text);
  assert.deepEqual(leadingWhen('수술 당일(12월 4일 금요일), 금식을 유지하세요.')?.when, '수술 당일(12월 4일 금요일)');
});

test('앞머리 꼴이 다르면 떼지 않는다', () => {
  assert.equal(leadingWhen('수술 전날 금식하세요.'), null);
  assert.equal(leadingWhen('평소 드시던 약은 수술 전날 (12월 3일) 알려 주세요.'), null);
  assert.equal(leadingWhen('수술 전날 (오후 상담) 오세요.'), null);
  assert.equal(leadingWhen('수술 전날 (12월 3일 목요일)'), null);
});
