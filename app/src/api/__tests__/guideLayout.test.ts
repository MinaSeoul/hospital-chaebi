import assert from 'node:assert/strict';
import { test } from 'node:test';
import { parseGuideLayout } from '../guideLayoutCore';

const raw = {
  groups: [
    { title: '접수·도착', emoji: '🏥', prohibited: false, item_ids: ['a1', 'a2'] },
    { title: '의료진 확인', emoji: '👩‍⚕️', prohibited: false, item_ids: ['c1'] },
  ],
  items: [
    { id: 'a1', emoji: '⏰', prohibited: false, keywords: ['30분 전까지'] },
    { id: 'a2', emoji: '🏥', prohibited: false, keywords: [] },
    { id: 'c1', emoji: '💊', prohibited: true },
  ],
};

test('AI 배치를 읽고, 제목과 같은 세부 이모지는 빼고, 약에는 빨간 X를 붙이지 않는다', () => {
  const layout = parseGuideLayout(raw, ['a1', 'a2', 'c1']);
  assert.ok(layout);
  assert.deepEqual(layout.groups.map((g) => [g.title, g.itemIds]), [['접수·도착', ['a1', 'a2']], ['의료진 확인', ['c1']]]);
  assert.deepEqual(layout.items.get('a1'), { mark: { emoji: '⏰', prohibited: false }, keywords: ['30분 전까지'] });
  assert.equal(layout.items.get('a2')?.mark, null);
  assert.deepEqual(layout.items.get('c1'), { mark: { emoji: '💊', prohibited: false }, keywords: [] });
});

test('빠지거나 겹치거나 모르는 안내가 있으면 쓰지 않는다', () => {
  assert.equal(parseGuideLayout(raw, ['a1', 'a2', 'c1', 'x9']), null);
  assert.equal(parseGuideLayout({ ...raw, groups: [...raw.groups, { title: '중복', emoji: '📌', prohibited: false, item_ids: ['a1'] }] }, ['a1', 'a2', 'c1']), null);
  assert.equal(parseGuideLayout({ groups: null, items: null }, ['a1']), null);
  assert.equal(parseGuideLayout(null, ['a1']), null);
});
