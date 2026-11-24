import { test } from 'node:test';
import assert from 'node:assert/strict';
import { BatchStageError, canAutomaticallyCrop, createBatchProcessor, parseBatchManifest } from '../batchWorkflow';
import type { LocalImage, NormalizedRect } from '../types';
import type { DocumentQuad } from '../../documentCapture/documentGeometry';

const image: LocalImage = { uri: 'file:///source.jpg', width: 1000, height: 1200 };
const corrected: LocalImage = { ...image, uri: 'file:///corrected.jpg',
  orientation: { degrees: 90, status: 'rotated' } };
const quad = [{ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 1, y: 1 }, { x: 0, y: 1 }] as const;
const mask: NormalizedRect = { id: '1', x: .1, y: .2, width: .3, height: .1, source: 'automatic', reason: '이름: 위치 규칙' };

function harness(failure?: string) {
  const seen: string[] = [];
  const removed: string[] = [];
  const process = createBatchProcessor({
    async prepare() { return image; },
    async detect() { return failure === 'no-boundary' ? null : failure === 'small-boundary'
      ? quad.map(p => ({ x: .2 + p.x * .6, y: .3 + p.y * .4 })) as DocumentQuad : [...quad]; },
    async correct(_image, corners) {
      if (failure === 'no-boundary' || failure === 'small-boundary') assert.deepEqual(corners, quad);
      return corrected;
    },
    async recognize(input) { seen.push('ocr:' + input.uri); if (failure === 'ocr') throw Error(); return []; },
    async codes(input) { seen.push('codes:' + input.uri); if (failure === 'codes') throw Error(); return [{ ...mask, reason: 'QR코드' }]; },
    privacy(pages) { assert.equal(pages.length, 1); seen.push('privacy'); return [[mask]]; },
    async save(input, masks) { seen.push('save:' + input.uri); assert.equal(masks.length, 2); return { width: 1000, height: 1200 }; },
    async remove(uri) { removed.push(uri); },
  });
  return { process, seen, removed };
}

test('batch uses the same corrected image for OCR, codes and redaction; output remains unreviewed', async () => {
  const h = harness();
  const result = await h.process('file:///input.jpg', 'file:///output.jpg');
  assert.deepEqual(h.seen, ['ocr:file:///corrected.jpg', 'codes:file:///corrected.jpg', 'privacy', 'save:file:///corrected.jpg']);
  assert.deepEqual(h.removed, [image.uri, corrected.uri]);
  assert.equal(result.status, 'needs_review');
  assert.equal(result.crop, 'corrected');
  assert.deepEqual(result.orientation, { degrees: 90, status: 'rotated' });
  assert.deepEqual(result.masks.map(m => m.category), ['이름', 'QR코드']);
  assert.ok(result.warnings.includes('no_text'));
  assert.ok(!JSON.stringify(result).includes('위치 규칙'));
});

test('no boundary keeps the full image and applies whitening before recognition', async () => {
  const h = harness('no-boundary');
  const result = await h.process('file:///input.jpg', 'file:///output.jpg');
  assert.equal(result.crop, 'original_no_boundary');
  assert.ok(result.warnings.includes('boundary_not_found'));
  assert.equal(result.enhancement, 'color_whitening');
  assert.equal(h.seen[0], 'ocr:file:///corrected.jpg');
  assert.deepEqual(h.removed, [image.uri, corrected.uri]);
});

test('OCR or barcode failures never export a partially masked file and clean working files', async () => {
  for (const stage of ['ocr', 'codes']) {
    const h = harness(stage);
    await assert.rejects(h.process('file:///input.jpg', 'file:///output.jpg'), error => error instanceof BatchStageError && error.stage === stage);
    assert.ok(!h.seen.some(v => v.startsWith('save:')));
    assert.deepEqual(h.removed, [image.uri, corrected.uri]);
  }
});

test('interior table boundaries are not automatically cropped', async () => {
  const h = harness('small-boundary');
  const result = await h.process('file:///input.jpg', 'file:///output.jpg');
  assert.equal(result.crop, 'original_uncertain_boundary');
  assert.equal(result.corners, null);
  assert.ok(result.detectedCorners);
  assert.ok(result.warnings.includes('boundary_too_small'));
  assert.equal(h.seen[0], 'ocr:file:///corrected.jpg');
  assert.ok(canAutomaticallyCrop([...quad]));
});

test('manifest rejects path traversal, duplicates, mismatched filenames and unsupported versions', () => {
  const good = { version: 1, items: [{ id: 'd-abc', file: 'd-abc.heic' }] };
  assert.deepEqual(parseBatchManifest(good), good);
  for (const input of [null, { ...good, version: 2 }, { version: 1, items: [] },
    { version: 1, items: [good.items[0], good.items[0]] },
    { version: 1, items: [{ id: '../abc', file: '../abc.jpg' }] },
    { version: 1, items: [{ id: 'd-abc', file: '../d-abc.jpg' }] },
    { version: 1, items: [{ id: 'd-abc', file: 'd-other.png' }] }]) {
    assert.throws(() => parseBatchManifest(input));
  }
});
