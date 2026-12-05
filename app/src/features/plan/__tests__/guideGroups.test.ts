import assert from 'node:assert/strict';
import { test } from 'node:test';
import { guideGroups } from '../guideGroups';
import type { InstructionView } from '../viewModel';

const view = (id: string, category: string, categoryLabel: string): InstructionView => ({
  id, category: category as InstructionView['category'], categoryLabel, important: false, group: 'prepare',
  text: `${id} 안내`, condition: null, review: { needsReview: false } as InstructionView['review'], evidence: [],
});

const items = [
  view('c1', 'caution', '주의사항'),
  view('a1', 'arrival', '접수·도착'),
  view('f1', 'fasting', '금식'),
  view('a2', 'arrival', '접수·도착'),
  view('a3', 'arrival', '접수·도착'),
];

test('AI 배치가 없으면 같은 종류를 한 상자로 묶고 제목은 한 번만 둔다', () => {
  const groups = guideGroups(items, null);
  assert.deepEqual(groups.map((g) => [g.title, g.items.map(({ item }) => item.id)]),
    [['접수·도착', ['a1', 'a2', 'a3']], ['금식', ['f1']], ['주의사항', ['c1']]]);
  assert.deepEqual([groups[1].emoji, groups[1].prohibited], ['🍚', true]);
});

test('AI 배치를 따르되 상자 안 순서는 원래 안내 순서를 지킨다', () => {
  const groups = guideGroups(items, {
    groups: [
      { title: '접수·도착', emoji: '🏥', prohibited: false, itemIds: ['a3', 'a1', 'a2'] },
      { title: '의료진 확인', emoji: '👩‍⚕️', prohibited: false, itemIds: ['c1', 'f1'] },
    ],
    marks: new Map([['a1', { emoji: '⏰', prohibited: false }]]),
  });
  assert.deepEqual(groups.map((g) => g.items.map(({ item }) => item.id)), [['a1', 'a2', 'a3'], ['c1', 'f1']]);
  assert.equal(groups[0].items[0].mark.emoji, '⏰');
  assert.equal(groups[0].items[1].mark.emoji, '🏥');
});

test('AI 배치가 지금 목록과 맞지 않으면 종류별로 묶는다', () => {
  const groups = guideGroups(items, {
    groups: [{ title: '접수·도착', emoji: '🏥', prohibited: false, itemIds: ['a1'] }],
    marks: new Map(),
  });
  assert.equal(groups.length, 3);
});
