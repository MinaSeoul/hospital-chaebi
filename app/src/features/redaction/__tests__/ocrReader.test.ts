import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createOcrReader, LocalOcrError, type OcrEngine } from '../ocrReader';
const box = { x: 0.1, y: 0.2, width: 0.5, height: 0.1 };
const engine = (overrides: Partial<OcrEngine> = {}): OcrEngine => ({
  getSupportedLanguages: async () => ['ko', 'en'],
  recognize: async () => ({ blocks: [{ lines: [{ text: '1944-12-27 81/M', boundingBox: box,
    elements: [{ text: '1944-12-27', boundingBox: box }, { text: '81/M', boundingBox: box }] }] }] }), ...overrides,
});
test('one Korean recognition call, no spelling correction, coordinates use the working image', async () => {
  const native = engine(); let calls = 0;
  const read = createOcrReader(() => engine({ recognize: async (uri, options) => {
    calls++; assert.equal(uri, 'file:///work/source.jpg');
    assert.equal(options.languageCorrection, false); assert.deepEqual(options.scriptHints, ['korean']);
    return native.recognize(uri, options);
  } }));
  const lines = await read('file:///work/source.jpg', 1000, 2000);
  assert.equal(calls, 1); assert.equal(lines[0].elements[0].text, '1944-12-27');
  assert.equal(lines[0].elements[1].text, '81/M');
  assert.equal(lines[0].frame.x, 100); assert.equal(lines[0].frame.y, 400);
  assert.ok(Math.abs(lines[0].frame.h - 200) < 0.001);
});
test('Korean unavailability never falls back to a Latin-only pass', async () => {
  const read = createOcrReader(() => engine({ getSupportedLanguages: async () => ['en'], recognize: async () => { assert.fail('recognition must not run'); } }));
  await assert.rejects(read('file:///a', 1, 1), error => error instanceof LocalOcrError && error.code === 'language');
});
test('empty recognition is distinguishable from failure', async () => {
  const read = createOcrReader(() => engine({ recognize: async () => ({ blocks: [] }) }));
  assert.deepEqual(await read('file:///a', 1, 1), []);
});
test('invalid coordinates fail instead of silently dropping private text', async () => {
  const read = createOcrReader(() => engine({ recognize: async () => ({ blocks: [{ lines: [{ text: 'private', boundingBox: { ...box, width: NaN }, elements: [] }] }] }) }));
  await assert.rejects(read('file:///a', 100, 100), LocalOcrError);
});
test('invalid dimensions do not load a native engine', async () => {
  const read = createOcrReader(() => { assert.fail('engine'); });
  await assert.rejects(read('file:///a', 0, 100), LocalOcrError);
});

test('native error codes are read from the code property', async () => {
  const read = createOcrReader(() => engine({ recognize: async () => { throw Object.assign(new Error('model missing'), { code: 'MODEL_NOT_AVAILABLE' }); } }));
  await assert.rejects(read('file:///a', 10, 10), error => error instanceof LocalOcrError && error.code === 'language');
});

test('zero-size elements retain text and use the valid enclosing line', async () => {
  for (const size of [{ width: 0, height: .01 }, { width: .01, height: 0 }]) {
    const read = createOcrReader(() => engine({ recognize: async () => ({ blocks: [{ lines: [{
      text: '성명 홍길동', boundingBox: box, elements: [
        { text: '성명', boundingBox: { ...box, width: .1 } },
        { text: '홍길동', boundingBox: { x: .25, y: .22, ...size } },
      ],
    }] }] }) }));
    const [line] = await read('file:///sample.jpg', 1000, 2000);
    assert.equal(line.elements[1].text, '홍길동');
    assert.deepEqual(line.elements[1].frame, line.frame);
    assert.equal(line.elements[0].frame.w, 100);
  }
});

test('invalid elements outside their enclosing line and nonfinite bounds still fail', async () => {
  for (const invalid of [{ ...box, width: NaN }, { ...box, width: -1 },
    { x: .9, y: .9, width: 0, height: .01 }]) {
    const read = createOcrReader(() => engine({ recognize: async () => ({ blocks: [{ lines: [{
      text: '성명 홍길동', boundingBox: box, elements: [{ text: '홍길동', boundingBox: invalid }],
    }] }] }) }));
    await assert.rejects(read('file:///sample.jpg', 1000, 2000), LocalOcrError);
  }
});
