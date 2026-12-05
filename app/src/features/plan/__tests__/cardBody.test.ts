import assert from 'node:assert/strict';
import { test } from 'node:test';
import { cardBody, whenRuns } from '../cardBody';

test('같은 때·날짜로 시작하는 이어진 안내는 때 줄 아래 하나로 모은다', () => {
  const texts = [
    '수술 전날 (12 월 3 일 목요일) 금식 시작 시간은 담당간호사의 안내에 따르세요.',
    '수술 전날 (12월 3일 목요일) 자정부터 물도 드시지 마세요.',
    '수술 당일 (12 월 4 일 금요일) 금식을 유지하세요.',
    '약은 임의로 중단하지 마세요.',
    '물은 소량만 드세요.',
  ];
  const runs = whenRuns(texts, (t) => cardBody(t).when);
  assert.deepEqual(runs.map((r) => [r.when, r.entries.length]), [
    ['수술 전날 (12 월 3 일 목요일)', 2],
    ['수술 당일 (12 월 4 일 금요일)', 1],
    [null, 1],
    [null, 1],
  ]);
  // 본문에는 때 줄이 다시 나오지 않는다.
  assert.equal(cardBody(texts[1]).body.includes('수술 전날'), false);
});
