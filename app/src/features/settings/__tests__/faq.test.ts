import assert from 'node:assert/strict';
import test from 'node:test';

import { FAQ } from '../faq';

test('질문마다 번호가 겹치지 않고 질문과 답이 있다', () => {
  assert.equal(new Set(FAQ.map(item => item.id)).size, FAQ.length);
  for (const item of FAQ) {
    assert.ok(item.question.trim().endsWith('?') || item.question.trim().endsWith('요.'), item.id);
    assert.ok(item.answer.trim().length > 20, item.id);
  }
});

test('확정되지 않은 서버 보관·삭제 기간을 약속하지 않는다', () => {
  for (const item of FAQ) assert.doesNotMatch(`${item.question}${item.answer}`, /\d+\s*일 (뒤|후|동안)|자동으로 (삭제|지워)/, item.id);
});
