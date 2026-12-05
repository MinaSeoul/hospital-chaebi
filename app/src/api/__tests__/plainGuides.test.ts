import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { Instruction, VisitEvent, VisitPlan } from '../../types/visitPlan';
import { applyDateEdits, editKey } from '../../features/plan/planEdits';
import {
  MAX_ITEMS_PER_REQUEST,
  PlainGuideUnavailableError,
  SAME_AS_ORIGINAL,
  createPlainGuideFetcher,
  parsePlainResponse,
  plainRequestItems,
  sameAsOriginal,
  type PlainRequestItem,
} from '../plainGuideCore';

const instruction = (id: string, text: string, overrides: Partial<Instruction> = {}): Instruction => ({
  instruction_id: id, category: 'fasting', text, applies_to: null, condition: null, timing: null,
  confidence: null, status: 'extracted', evidence_ids: ['e1'], needs_review: false, review_reason: null,
  ...overrides,
});

const answer = (items: PlainRequestItem[], text = (i: PlainRequestItem) => `쉬운 ${i.text}`) => ({
  items: items.map((i) => ({ id: i.id, plain_text: text(i), reason: null })),
  cached: 0,
});

test('only confirmed instructions are sent', () => {
  const items = plainRequestItems([
    instruction('i1', '검사 8시간 전부터 금식하십시오.', { condition: '오전 검사인 경우' }),
    instruction('i2', '금', { needs_review: true, review_reason: 'insufficient_evidence' }),
    instruction('i3', '   '),
  ]);
  assert.deepEqual(items, [{ id: 'i1', category: 'fasting', text: '검사 8시간 전부터 금식하십시오.', condition: '오전 검사인 경우', protected_terms: [] }]);
});

test('link-only review permits plain text but content uncertainty stays blocked', () => {
  const items = plainRequestItems([
    instruction('link', '검사 전날 오후 9시부터 금식하십시오.', { condition: '오전 검사인 경우', needs_review: true,
      review_reason: 'unclear_event_link', review_details: { content: null, linking: 'unclear_event_link' } }),
    instruction('both', '8시간 금식', { needs_review: true, review_reason: 'unclear_event_link',
      review_details: { content: 'illegible', linking: 'unclear_event_link' } }),
    instruction('legacy', '금', { needs_review: true, review_reason: null }),
  ]);
  assert.deepEqual(items.map(i => i.id), ['link']);
  assert.equal(items[0].condition, '오전 검사인 경우');
});

test('a local content confirmation enables plain text without changing the original plan', () => {
  const original = { document_id: 'p', events: [exam('a1', '위내시경')],
    instructions: [instruction('i1', '위내시경 전날 금식하십시오.', { applies_to: ['a1'], needs_review: true,
      review_reason: 'insufficient_evidence' })] } as VisitPlan;
  const current = applyDateEdits(original, { [editKey('p', 'a1')]: { confirmed: ['instruction:i1'] } });
  assert.equal(plainRequestItems(original.instructions).length, 0);
  const items = plainRequestItems(current.instructions, current.events);
  assert.deepEqual(items[0].protected_terms, ['위내시경']);
  assert.equal(items[0].text, original.instructions[0].text);
  assert.equal(original.instructions[0].needs_review, true);
});

test('same sentence is requested once and cached', async () => {
  const calls: PlainRequestItem[][] = [];
  const { fetchPlainGuides } = createPlainGuideFetcher(async (items) => { calls.push(items); return answer(items); });
  const items = plainRequestItems([instruction('i1', '물도 드시면 안 됩니다.'), instruction('i2', '물도 드시면 안 됩니다.')]);
  const first = await fetchPlainGuides(items);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].length, 1);
  assert.equal(first.get('i1')?.plainText, '쉬운 물도 드시면 안 됩니다.');
  assert.equal(first.get('i2')?.plainText, '쉬운 물도 드시면 안 됩니다.');
  await fetchPlainGuides(items);
  assert.equal(calls.length, 1);
});

test('large plans are split into server-sized batches', async () => {
  const sizes: number[] = [];
  const { fetchPlainGuides } = createPlainGuideFetcher(async (items) => { sizes.push(items.length); return answer(items); });
  const many = Array.from({ length: MAX_ITEMS_PER_REQUEST + 5 }, (_, n) => instruction(`i${n}`, `안내 ${n}`));
  const result = await fetchPlainGuides(plainRequestItems(many));
  assert.deepEqual(sizes, [MAX_ITEMS_PER_REQUEST, 5]);
  assert.equal(result.size, MAX_ITEMS_PER_REQUEST + 5);
});

test('rejected or missing answers keep the original', async () => {
  const { fetchPlainGuides } = createPlainGuideFetcher(async () => ({
    items: [{ id: 'i1', plain_text: null, reason: 'numbers_changed' }],
  }));
  const result = await fetchPlainGuides(plainRequestItems([instruction('i1', '8시간 금식'), instruction('i2', '물 금지')]));
  assert.deepEqual(result.get('i1'), { plainText: null, reason: 'numbers_changed' });
  assert.deepEqual(result.get('i2'), { plainText: null, reason: 'kept_original' });
});

test('server failure is reported and not cached', async () => {
  let fail = true;
  const { fetchPlainGuides } = createPlainGuideFetcher(async (items) => {
    if (fail) throw new PlainGuideUnavailableError('plain_unavailable');
    return answer(items);
  });
  const items = plainRequestItems([instruction('i1', '8시간 금식')]);
  await assert.rejects(fetchPlainGuides(items), (e: unknown) => e instanceof PlainGuideUnavailableError);
  fail = false;
  assert.equal((await fetchPlainGuides(items)).get('i1')?.plainText, '쉬운 8시간 금식');
});

test('malformed response is an error', () => {
  for (const body of [null, {}, { items: 'x' }]) {
    assert.throws(() => parsePlainResponse(body), PlainGuideUnavailableError);
  }
});

const exam = (id: string, name: string, needsReview = false): VisitEvent => ({
  event_id: id, kind: 'exam', times: [],
  fields: { exam_name: {
    value: name, confidence: null, evidence_ids: ['e1'], review_reason: null,
    needs_review: needsReview, status: needsReview ? 'needs_review' : 'extracted',
  } },
});

test('exam names written in the instruction are protected', () => {
  const events = [exam('a1', '흉부 CT'), exam('a2', '위내시경'), exam('a3', '대장내시경', true)];
  const items = plainRequestItems([
    instruction('i1', '흉부CT 검사 4시간 전부터 금식하십시오.', { applies_to: ['a1', 'a2'] }),
    instruction('i2', '대장내시경 전날 약을 드십시오.', { applies_to: ['a3'] }),
    instruction('i3', '위내시경 전날 금식하십시오.', { applies_to: null }),
  ], events);
  assert.deepEqual(items.map((i) => i.protected_terms), [['흉부 CT'], [], []]);
});

test('only a change of sentence ending counts as the same as the original', () => {
  assert.ok(sameAsOriginal('1. 운동부하검사 전 3시간 동안 금식하시기 바랍니다.', '운동부하검사 전 3시간 동안 금식하세요.'));
  assert.ok(sameAsOriginal('금식.', '금식하세요.'));
  assert.ok(sameAsOriginal('◆ 예약증을 준비해 주십시오.', '예약증을 준비해 주세요.'));
  assert.ok(sameAsOriginal('담당의료진에게 꼭 미리 알려주시기 바랍니다.', '담당 의료진에게 꼭 미리 알려 주세요.'));
  assert.ok(sameAsOriginal('이 예약서를 제출해\n주십시오.', '이 예약서를 제출해 주세요.'));
  assert.ok(sameAsOriginal('3) 소변이 옷에 묻지 않게 하십시오.\n검사 직전에 소변을 한 번 더 보시기 바랍니다.',
    '소변이 옷에 묻지 않게 하세요. 검사 직전에 소변을 한 번 더 보세요.'));
});

test('a changed word, particle, number or prohibition is a real difference', () => {
  assert.ok(!sameAsOriginal('외래 채혈시간 평일: 7:30', '외래 채혈시간은 평일 7:30이에요.'));
  assert.ok(!sameAsOriginal('조영제 급속 주입으로 부종이 생길수도 있습니다.', '조영제를 빠르게 넣으면 부을 수도 있습니다.'));
  assert.ok(!sameAsOriginal('3시간 동안 금식하십시오.', '4시간 동안 금식하세요.'));
  assert.ok(!sameAsOriginal('물도 드시면 됩니다.', '물도 드시면 안 됩니다.'));
  assert.ok(!sameAsOriginal('', ''));
});

test('a condition the plain text repeats is compared together with the text', () => {
  assert.ok(sameAsOriginal('혈당 강하제를 복용하지 마십시오.', '당뇨환자의 경우 혈당 강하제를 복용하지 마세요.', '당뇨환자의 경우'));
  assert.ok(sameAsOriginal('당뇨환자의 경우 혈당 강하제를 복용하지 마십시오.', '당뇨환자의 경우 혈당 강하제를 복용하지 마세요.', '당뇨환자의 경우'));
  assert.ok(!sameAsOriginal('혈당 강하제를 복용하지 마십시오.', '혈당 강하제를 복용하지 마세요.', '당뇨환자의 경우'));
});

test('an answer that only changes the ending is kept as the original without a note', async () => {
  const { fetchPlainGuides } = createPlainGuideFetcher(async () => ({
    items: [{ id: 'i1', plain_text: '검사 전 3시간 동안 금식하세요.', reason: null },
      { id: 'i2', plain_text: '검사 전 3시간 동안 아무것도 드시지 마세요.', reason: null }],
  }));
  const result = await fetchPlainGuides(plainRequestItems([
    instruction('i1', '검사 전 3시간 동안 금식하시기 바랍니다.'),
    instruction('i2', '검사 전 3시간 동안 금식 하십시오. 물도 안 됩니다.'),
  ]));
  assert.deepEqual(result.get('i1'), { plainText: null, reason: SAME_AS_ORIGINAL });
  assert.equal(result.get('i2')?.plainText, '검사 전 3시간 동안 아무것도 드시지 마세요.');
});
