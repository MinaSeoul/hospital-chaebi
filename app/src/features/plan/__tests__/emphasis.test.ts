import assert from 'node:assert/strict';
import { test } from 'node:test';
import { emphasize } from '../emphasis';

const strong = (text: string) => emphasize(text).filter((s) => s.strong).map((s) => s.text);

test('언제와 금지·중단 표현을 굵게 고른다', () => {
  assert.deepEqual(strong('검사 예정시간을 기준으로 4시간 전부터는 금식하십시오.'), ['4시간 전부터', '금식']);
  assert.deepEqual(strong('당뇨약을 드시는 분은 검사당일과 검사 후 약 48시간 동안 투약을 중단하셔야 합니다.'),
    ['검사당일', '약 48시간 동안', '중단']);
  assert.deepEqual(strong('혈당 강하제를 복용하지 마십시오.'), ['복용하지 마십시오']);
  assert.deepEqual(strong('전날 밤 9시부터 물도 드시지 마세요.'), ['전날', '밤 9시부터', '드시지 마세요']);
  assert.deepEqual(strong('파스는 사용하지 마세요.'), ['사용하지 마세요']);
  assert.deepEqual(strong('08:30까지 신분증을 지참해 주세요.'), ['08:30까지', '지참']);
});

test('원문 글자는 그대로 이어 붙인다', () => {
  const text = '검사 전날 저녁 8시 이후 금식, 복용 중인 약은 반드시 알려 주세요.';
  assert.equal(emphasize(text).map((s) => s.text).join(''), text);
});

test('굵게 할 말이 없으면 한 덩어리로 둔다', () => {
  assert.deepEqual(emphasize('편한 옷을 입고 오세요.'), [{ text: '편한 옷을 입고 오세요.', strong: false }]);
});

const kinds = (text: string) => emphasize(text).filter((s) => s.strong).map((s) => [s.text, s.kind]);

test('때·금지·짚어 둘 말을 나눠 상세 안내에서 금지만 색을 칠할 수 있게 한다', () => {
  const text = '수술 전날 (12 월 3 일 목요일) 평소 복용 중인 약을 알려주세요. 약은 임의로 중단하거나 복용하지 마세요.';
  assert.deepEqual(kinds(text), [['수술 전날', 'when'], ['중단', 'what'], ['복용하지 마세요', 'what']]);
  assert.deepEqual(kinds('음식, 물의 섭취 가능 여부를 반드시 확인해 주세요.'), [['반드시', 'note']]);
  assert.deepEqual(kinds('08:30까지 신분증을 지참해 주세요.'), [['08:30까지', 'when'], ['지참', 'note']]);
});
