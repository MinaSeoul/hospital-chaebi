import assert from 'node:assert/strict';
import { test } from 'node:test';
import { splitSentences, stripLeadingNumber, stripListMarks, tidyText } from '../tidyText';

test('글 상자 폭을 채운 줄 끝에서 잘린 낱말은 붙인다', () => {
  assert.equal(tidyText('조영제 주사 후 드물게 두드러기나 호흡곤란 같은 심한 부작\n용이 유발될 수 있으며'),
    '조영제 주사 후 드물게 두드러기나 호흡곤란 같은 심한 부작용이 유발될 수 있으며');
  assert.equal(tidyText('부작용에 대한 준비가 갖추어져 있어 두려워 하실 필요는 전혀 없으며 만약의 경\n우를 대비하여'),
    '부작용에 대한 준비가 갖추어져 있어 두려워 하실 필요는 전혀 없으며 만약의 경우를 대비하여');
});

test('제목·목록처럼 짧은 줄과 조사·어미로 끝난 줄 뒤의 한글은 한 칸 띄운다', () => {
  assert.equal(tidyText('보호자 출입기준\n병동 환자 면회 전면 금지'), '보호자 출입기준 병동 환자 면회 전면 금지');
  assert.equal(tidyText('당일 ( 11:30 )시 부터 금식\n소량의 물은 섭취하셔도 됩니다.'), '당일 ( 11:30 )시 부터 금식 소량의 물은 섭취하셔도 됩니다.');
  assert.equal(tidyText('메트폴민 성분 포함 당뇨약\n총 5일 복용 중단'), '메트폴민 성분 포함 당뇨약 총 5일 복용 중단');
  assert.equal(tidyText('혈압약, 심장약, 천식약, 간질약은 수술 당일 금식이라도\n복용 하세요.'), '혈압약, 심장약, 천식약, 간질약은 수술 당일 금식이라도 복용 하세요.');
  assert.equal(tidyText('조영제에 의한 부작용이 있을 수 있습니다. 특히 알레르기, 천식환자, 심장병 등\n과거 약품 부작용의 경험이 있는 분'),
    '조영제에 의한 부작용이 있을 수 있습니다. 특히 알레르기, 천식환자, 심장병 등 과거 약품 부작용의 경험이 있는 분');
});

test('other line breaks become a space', () => {
  assert.equal(tidyText('수 있습니다.\n유사시 연락'), '수 있습니다. 유사시 연락');
  assert.equal(tidyText('(예약 시간 1시간 전~30분 전)\n단, 접수'), '(예약 시간 1시간 전~30분 전) 단, 접수');
});

test('leading bullet marks are removed but numbers and minus signs inside stay', () => {
  assert.equal(tidyText('■ 검사 예정시간을 기준으로'), '검사 예정시간을 기준으로');
  assert.equal(tidyText('★ 원활한 검사'), '원활한 검사');
  assert.equal(tidyText('검사 2-3일 전'), '검사 2-3일 전');
});

test('bullet marks at the start of a new line become a space', () => {
  assert.equal(tidyText('검사 전 금식\n■ 물은 드셔도 됩니다'), '검사 전 금식 물은 드셔도 됩니다');
  assert.equal(tidyText('준비물\n- 신분증'), '준비물 신분증');
  assert.equal(tidyText('-5도 이하'), '-5도 이하');
});

test('decorative symbols are removed anywhere in the text', () => {
  assert.equal(tidyText('검사 전 ★ 금식 ★ 하세요'), '검사 전 금식 하세요');
  assert.equal(tidyText('♥ 물은 ◈ 드셔도 ❖ 됩니다 ✔'), '물은 드셔도 됩니다');
  assert.equal(tidyText('☞ 신분증 지참 ※ 필수'), '신분증 지참 필수');
  assert.equal(tidyText('😊 안내 ✓ 확인'), '안내 확인');
});

test('asterisks used as bullets or emphasis are removed but masked numbers stay', () => {
  assert.equal(tidyText('*검사 전 금식*'), '검사 전 금식');
  assert.equal(tidyText('** 주의 사항'), '주의 사항');
  assert.equal(tidyText('010-8921-****'), '010-8921-****');
});

test('numbers, units, ranges and middle dots are kept', () => {
  assert.equal(tidyText('체온 37.5℃ 이상, 2~3일 전, 진료·검사 ❶ 순서'), '체온 37.5℃ 이상, 2~3일 전, 진료·검사 ❶ 순서');
  assert.equal(tidyText('1시간 전(10:30) 5% 용액'), '1시간 전(10:30) 5% 용액');
});

test('check, pointer and arrow list marks are removed from display text', () => {
  assert.equal(tidyText('✔ 마스크 반드시 착용해주세요'), '마스크 반드시 착용해주세요');
  assert.equal(tidyText('√ 당뇨약 수술당일 복용을 중단 하십시오.'), '당뇨약 수술당일 복용을 중단 하십시오.');
  assert.equal(tidyText('☞ 드시던 약\n⊙ 귀중품은 가져오지 마세요.'), '드시던 약 귀중품은 가져오지 마세요.');
});

test('stripListMarks keeps line breaks and arrows inside a line', () => {
  assert.equal(stripListMarks('☆ 금식시간 : 오전 8시\n☆ 물도 드시면 안 됩니다'), '금식시간 : 오전 8시\n물도 드시면 안 됩니다');
  assert.equal(stripListMarks('← 모든 악세서리\n오세요.'), '모든 악세서리\n오세요.');
  assert.equal(stripListMarks('1층 응급실 → 원무과 → 5층 501호'), '1층 응급실 → 원무과 → 5층 501호');
  assert.equal(stripListMarks('검사 2-3일 전'), '검사 2-3일 전');
  assert.equal(stripListMarks('-5도 이하'), '-5도 이하');
  assert.equal(stripListMarks('준비물\n- 신분증'), '준비물\n신분증');
});

test('카드에 보여 줄 때 맨 앞 목록 번호만 뗀다', () => {
  assert.equal(stripLeadingNumber('1. 수술 전날 금식하세요.'), '수술 전날 금식하세요.');
  assert.equal(stripLeadingNumber('2) 물은 드셔도 돼요.'), '물은 드셔도 돼요.');
  assert.equal(stripLeadingNumber('① 신분증 지참'), '신분증 지참');
  assert.equal(stripLeadingNumber('1.5mg 한 알을 드세요.'), '1.5mg 한 알을 드세요.');
  assert.equal(stripLeadingNumber('12월 3일에 오세요.'), '12월 3일에 오세요.');
  assert.equal(stripLeadingNumber('3. '), '3. ');
});

test('문장마다 나누되 글자는 그대로 둔다', () => {
  const text = '평소 복용 중인 약을 담당간호사에게 알려주세요. 약은 임의로 중단하거나 복용하지 마세요.';
  assert.deepEqual(splitSentences(text), ['평소 복용 중인 약을 담당간호사에게 알려주세요.', '약은 임의로 중단하거나 복용하지 마세요.']);
  assert.equal(splitSentences(text).join(' '), text);
  assert.deepEqual(splitSentences('아스피린 3.5 mg은 중단합니다. 물은 됩니다.'), ['아스피린 3.5 mg은 중단합니다.', '물은 됩니다.']);
  assert.deepEqual(splitSentences('금식(물도 안 됩니다. 껌도 안 돼요) 후 오세요.'), ['금식(물도 안 됩니다. 껌도 안 돼요) 후 오세요.']);
  assert.deepEqual(splitSentences('검사 당일 오전 8시 도착'), ['검사 당일 오전 8시 도착']);
});

test('‘따라’, ‘거쳐’처럼 연결 어미로 끝난 줄은 다음 줄과 띄어 쓴다', () => {
  assert.equal(tidyText('수술 및 마취에 대한 설명을 듣고 동의서를 확인합니다. 보호자분도 안내에 따라\n함께 대기해 주세요.'),
    '수술 및 마취에 대한 설명을 듣고 동의서를 확인합니다. 보호자분도 안내에 따라 함께 대기해 주세요.');
  assert.equal(tidyText('수술실 이동 전 환자 확인 및 수술 부위 확인을 진행합니다. 수술 후 회복실을 거쳐 상태에 따라\n병실로 이동합니다.'),
    '수술실 이동 전 환자 확인 및 수술 부위 확인을 진행합니다. 수술 후 회복실을 거쳐 상태에 따라 병실로 이동합니다.');
});
