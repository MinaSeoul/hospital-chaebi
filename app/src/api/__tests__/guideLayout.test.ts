import assert from 'node:assert/strict';
import { test } from 'node:test';
import { parseGuideLayout, type LayoutRequestItem } from '../guideLayoutCore';

const request: LayoutRequestItem[] = [
  { id: 'a1', category: 'arrival', text: '예약 시각 30분 전까지 도착하십시오.', condition: null },
  { id: 'd1', category: 'other', text: '수술복으로 갈아입고 화장과 매니큐어도 제거해 주세요.', condition: null },
];

const unit = (id: string, text: string, extra: Record<string, unknown> = {}) => {
  const [itemId, index] = id.split('#');
  return { id, item_id: itemId, index: Number(index), count: itemId === 'd1' ? 2 : 1, text, emoji: '', prohibited: false, keywords: [], info: false, bring: false, ...extra };
};

const raw = {
  groups: [
    { title: '접수·도착', emoji: '🏥', prohibited: false, item_ids: ['a1#0'] },
    { title: '수술 당일 준비', emoji: '👕', prohibited: false, item_ids: ['d1#0'] },
    { title: '주의사항', emoji: '⚠️', prohibited: false, item_ids: ['d1#1'] },
  ],
  units: [
    unit('a1#0', request[0].text, { emoji: '⏰', keywords: ['30분 전까지'] }),
    unit('d1#0', '수술복으로 갈아입고', { emoji: '👕' }),
    unit('d1#1', '화장과 매니큐어도 제거해 주세요.', { emoji: '💄', prohibited: true }),
  ],
};

test('AI가 자른 조각과 묶음을 읽고, 제목과 같은 조각 이모지는 뺀다', () => {
  const layout = parseGuideLayout(raw, request);
  assert.ok(layout);
  assert.deepEqual(layout.groups.map((g) => [g.title, g.unitIds]), [['접수·도착', ['a1#0']], ['수술 당일 준비', ['d1#0']], ['주의사항', ['d1#1']]]);
  assert.deepEqual(layout.units.get('a1#0')?.mark, { emoji: '⏰', prohibited: false });
  assert.equal(layout.units.get('d1#0')?.mark, null);
  assert.deepEqual(layout.units.get('d1#1')?.mark, { emoji: '💄', prohibited: true });
});

test('약에는 빨간 X를 붙이지 않는다', () => {
  const layout = parseGuideLayout({ ...raw, units: [raw.units[0], raw.units[1], { ...raw.units[2], emoji: '💊' }] }, request);
  assert.equal(layout?.units.get('d1#1')?.mark?.prohibited, false);
});

test('조각을 이어 붙인 글이 원문과 다르면 쓰지 않는다', () => {
  const changed = { ...raw, units: [raw.units[0], raw.units[1], { ...raw.units[2], text: '화장은 지워 주세요.' }] };
  assert.equal(parseGuideLayout(changed, request), null);
  const spaced = { ...raw, units: [raw.units[0], { ...raw.units[1], text: '수술복으로  갈아\n입고' }, raw.units[2]] };
  assert.ok(parseGuideLayout(spaced, request), '공백 차이만 있으면 받는다');
});

test('빠지거나 겹치거나 모르는 조각이 있으면 쓰지 않는다', () => {
  assert.equal(parseGuideLayout({ ...raw, groups: raw.groups.slice(0, 2) }, request), null);
  assert.equal(parseGuideLayout({ ...raw, groups: [...raw.groups, { title: '중복', emoji: '📌', prohibited: false, item_ids: ['a1#0'] }] }, request), null);
  assert.equal(parseGuideLayout(raw, [...request, { id: 'x9', category: 'other', text: '모르는 안내', condition: null }]), null);
  assert.equal(parseGuideLayout({ groups: null, units: null }, request), null);
  assert.equal(parseGuideLayout(null, request), null);
});
