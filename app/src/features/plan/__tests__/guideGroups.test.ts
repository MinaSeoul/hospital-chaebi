import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { LayoutUnit } from '../../../api/guideLayoutCore';
import { guideGroups } from '../guideGroups';
import { checkEntries } from '../partChecks';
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

const unit = (itemId: string, index = 0, count = 1, extra: Partial<LayoutUnit> = {}): [string, LayoutUnit] => {
  const id = `${itemId}#${index}`;
  return [id, { id, itemId, index, count, text: `${itemId} 조각 ${index}`, mark: null, keywords: [], info: false, bring: false, ...extra }];
};

test('AI 배치가 없으면 같은 종류를 한 상자로 묶고 제목은 한 번만 둔다', () => {
  const groups = guideGroups(items, null);
  assert.deepEqual(groups.map((g) => [g.title, g.items.map(({ item }) => item.id)]),
    [['접수·도착', ['a1', 'a2', 'a3']], ['금식', ['f1']], ['주의사항', ['c1']]]);
  assert.deepEqual([groups[1].emoji, groups[1].prohibited], ['🍚', true]);
  assert.ok(groups.every((g) => g.items.every(({ mark, keywords, part }) => mark === null && keywords === null && part === null)));
});

test('AI 배치를 따르되 상자 안 순서는 원래 안내 순서를 지킨다', () => {
  const groups = guideGroups(items, {
    groups: [
      { title: '접수·도착', emoji: '🏥', prohibited: false, unitIds: ['a3#0', 'a1#0', 'a2#0'] },
      { title: '의료진 확인', emoji: '👩‍⚕️', prohibited: false, unitIds: ['c1#0', 'f1#0'] },
    ],
    units: new Map([
      unit('a1', 0, 1, { mark: { emoji: '⏰', prohibited: false }, keywords: ['30분 전까지'] }),
      unit('a2', 0, 1, { mark: { emoji: '🏥', prohibited: false } }),
      unit('a3'), unit('c1'), unit('f1'),
    ]),
  });
  assert.deepEqual(groups.map((g) => g.items.map(({ item }) => item.id)), [['a1', 'a2', 'a3'], ['c1', 'f1']]);
  assert.equal(groups[0].items[0].mark?.emoji, '⏰');
  assert.deepEqual(groups[0].items[0].keywords, ['30분 전까지']);
  // 제목(🏥)과 같은 이모지는 줄마다 되풀이하지 않는다.
  assert.equal(groups[0].items[1].mark, null);
  // 자르지 않은 안내는 안내 id로 체크한다.
  assert.deepEqual(groups[0].items.map(({ key, part }) => [key, part]), [['a1', null], ['a2', null], ['a3', null]]);
});

test('한 안내를 자른 조각은 다른 상자에 나뉘어 들어가고 조각 id로 체크한다', () => {
  const groups = guideGroups(items, {
    groups: [
      { title: '접수·도착', emoji: '🏥', prohibited: false, unitIds: ['a1#0', 'a2#0', 'a3#0', 'f1#0'] },
      { title: '주의사항', emoji: '⚠️', prohibited: false, unitIds: ['c1#1'] },
      { title: '수술 진행', emoji: '🛏️', prohibited: false, unitIds: ['c1#0'] },
    ],
    units: new Map([unit('a1'), unit('a2'), unit('a3'), unit('f1'),
      unit('c1', 0, 2, { info: true }), unit('c1', 1, 2, { mark: { emoji: '💄', prohibited: true } })]),
  });
  const [caution, info] = [groups[1].items[0], groups[2].items[0]];
  assert.deepEqual([caution.key, caution.part, caution.mark], ['c1#1', { index: 1, count: 2, text: 'c1 조각 1' }, { emoji: '💄', prohibited: true }]);
  assert.deepEqual([info.key, info.info], ['c1#0', true]);
});

test('AI 배치가 지금 목록과 맞지 않으면 종류별로 묶는다', () => {
  const groups = guideGroups(items, {
    groups: [{ title: '접수·도착', emoji: '🏥', prohibited: false, unitIds: ['a1#0'] }],
    units: new Map([unit('a1')]),
  });
  assert.equal(groups.length, 3);
});

test('체크칸은 준비물 줄에만 둔다', () => {
  const list = [view('b1', 'bring', '준비물'), view('c1', 'caution', '주의사항')];
  // AI 배치가 없으면 준비물 종류만
  assert.deepEqual(checkEntries(guideGroups(list, null)).map((e) => e.key), ['b1']);
  const groups = guideGroups(list, {
    groups: [{ title: '준비물', emoji: '🎒', prohibited: false, unitIds: ['b1#0', 'b1#1', 'c1#0'] }],
    units: new Map([unit('b1', 0, 2, { bring: true }), unit('b1', 1, 2, { info: true }), unit('c1', 0, 1, { bring: false })]),
  });
  assert.deepEqual(checkEntries(groups).map((e) => e.key), ['b1#0']);
});
