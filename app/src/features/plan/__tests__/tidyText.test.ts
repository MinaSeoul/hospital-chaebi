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
