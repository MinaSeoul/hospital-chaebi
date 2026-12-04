import assert from 'node:assert/strict';
import { test } from 'node:test';
import { tidyText } from '../tidyText';

test('line breaks inside a Korean word are joined', () => {
  assert.equal(tidyText('심한 부작\n용이 유발될 수 있으며'), '심한 부작용이 유발될 수 있으며');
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
