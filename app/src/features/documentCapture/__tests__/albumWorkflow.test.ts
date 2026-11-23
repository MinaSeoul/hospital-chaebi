import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import { createAlbumProcessor } from '../albumWorkflow';
import { fullImageQuad, moveDocumentCorner, validDocumentQuad } from '../documentGeometry';
import { acceptPreparedImage, addImages, clearImageSession, getImageSession, setPendingImage } from '../../redaction/sessionStore';
import { createOcrProcessor } from '../../redaction/ocrWorkflow';
import type { LocalImage } from '../../redaction/types';

const original = { uri: 'file:///work/source-1-1.jpg', width: 1600, height: 2000 };
const corrected = { uri: 'file:///work/source-2-2.jpg', width: 900, height: 1200 };
beforeEach(clearImageSession);

test('accepting a corrected photo sends only its coordinates and file to both recognition engines', async () => {
  setPendingImage({ image: original });
  const calls: unknown[] = [];
  const corners = [[0.05, 0.05], [0.95, 0.05], [0.95, 0.95], [0.05, 0.95]];
  const processor = createAlbumProcessor({ engine: () => ({
    detectDocument: async uri => { calls.push(uri); return corners; },
    rectifyDocument: async (uri, quad) => { calls.push([uri, quad]); return corrected; },
  }), remove: async () => {} });
  const preview = await processor.autoPreview(original, () => true);
  assert.equal(preview?.status, 'corrected');
  assert.deepEqual(calls, [original.uri, [original.uri, corners]]);
  assert.equal(getImageSession().pages.length, 0);
  assert.equal(getImageSession().pending?.image.uri, original.uri);
  assert.equal(acceptPreparedImage(original.uri, preview!.image), true);
  const inputs: LocalImage[] = [];
  await createOcrProcessor(async image => { inputs.push(image); return []; }, () => [],
    async image => { inputs.push(image); return []; })();
  assert.deepEqual(inputs, [corrected, corrected]);
  assert.equal(getImageSession().pending, null);
  assert.equal(getImageSession().pages[0].source.uri, corrected.uri);
});

test('missing or small boundaries whiten the full image without cropping; manual correction remains available', async () => {
  for (const corners of [null, [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]]]) {
    const corrections: number[][][] = [];
    const processor = createAlbumProcessor({ engine: () => ({ detectDocument: async () => corners,
      rectifyDocument: async (_uri, quad) => { corrections.push(quad); return corrected; } }), remove: async () => {} });
    const preview = await processor.autoPreview(original, () => true);
    assert.equal(preview?.status, corners ? 'uncertain_boundary' : 'no_boundary');
    assert.deepEqual(preview?.image, corrected);
    assert.deepEqual(corrections, [[[0, 0], [1, 0], [1, 1], [0, 1]]]);
    assert.deepEqual(await processor.correct(original, fullImageQuad(), () => true), corrected);
    assert.equal(corrections.length, 2);
  }
});

test('native detection and correction errors leave an original preview', async () => {
  for (const failure of ['detect', 'correct']) {
    const removed: string[] = [];
    const processor = createAlbumProcessor({ engine: () => ({
      detectDocument: async () => {
        if (failure === 'detect') throw new Error('native unavailable');
        return [[0, 0], [1, 0], [1, 1], [0, 1]];
      },
      rectifyDocument: async () => { throw new Error('decode failed'); },
    }), remove: async uri => { removed.push(uri); } });
    const preview = await processor.autoPreview(original, () => true);
    assert.equal(preview?.status, 'failed');
    assert.deepEqual(preview?.image, original);
    assert.deepEqual(removed, []);
  }
});

test('leaving while detection is pending skips correction and returns no preview', async () => {
  let current = true; let corrections = 0; let resolve!: (corners: number[][]) => void;
  const processor = createAlbumProcessor({ engine: () => ({
    detectDocument: () => new Promise(done => { resolve = done; }),
    rectifyDocument: async () => { corrections++; return corrected; },
  }), remove: async () => {} });
  const job = processor.autoPreview(original, () => current);
  current = false; resolve([[0, 0], [1, 0], [1, 1], [0, 1]]);
  assert.equal(await job, null);
  assert.equal(corrections, 0);
});

test('keeping the original bypasses correction and still starts normal recognition', () => {
  setPendingImage({ image: original });
  assert.equal(acceptPreparedImage(original.uri, original), true);
  const [page] = getImageSession().pages;
  assert.deepEqual(page.source, original);
  assert.equal(page.ocrStatus, 'pending'); assert.equal(page.barcodeStatus, 'pending');
});

test('replaced photos, cancelled sessions and the page limit cannot accept an old correction', () => {
  setPendingImage({ image: corrected });
  assert.equal(acceptPreparedImage(original.uri, corrected), false);
  clearImageSession();
  assert.equal(acceptPreparedImage(original.uri, corrected), false);
  addImages(Array.from({ length: 5 }, () => original)); setPendingImage({ image: original });
  assert.equal(acceptPreparedImage(original.uri, corrected), false);
  assert.equal(getImageSession().pages.length, 5);
});

test('crossed corners, tiny regions and invalid native coordinates are rejected', async () => {
  const full = fullImageQuad();
  assert.equal(validDocumentQuad(full), true);
  assert.equal(validDocumentQuad([full[0], full[2], full[1], full[3]]), false);
  assert.equal(validDocumentQuad(full.map(p => ({ x: p.x * 0.01, y: p.y * 0.01 }))), false);
  assert.deepEqual(moveDocumentCorner(full, 0, { x: 2, y: 2 }), full);
  assert.equal(validDocumentQuad(moveDocumentCorner(full, 0, { x: 0.1, y: 0.2 })), true);
  let calls = 0;
  const engine = { detectDocument: async () => [[NaN, 0], [1, 0], [1, 1], [0, 1]],
    rectifyDocument: async () => { calls++; return corrected; } };
  const processor = createAlbumProcessor({ engine: () => engine, remove: async () => {} });
  await assert.rejects(processor.detect(original));
  await assert.rejects(processor.correct(original, [full[0], full[2], full[1], full[3]], () => true));
  assert.equal(calls, 0);
});

test('late correction after leaving the screen deletes its output without accepting it', async () => {
  const removed: string[] = []; let current = true; let resolve!: (image: LocalImage) => void;
  const processor = createAlbumProcessor({ engine: () => ({ detectDocument: async () => null,
    rectifyDocument: () => new Promise(done => { resolve = done; }) }), remove: async uri => { removed.push(uri); } });
  const job = processor.correct(original, fullImageQuad(), () => current);
  current = false; resolve(corrected);
  assert.equal(await job, null); assert.deepEqual(removed, [corrected.uri]);
  assert.equal(getImageSession().pages.length, 0);
});

test('manual rotation uses the displayed image and keeps its swapped dimensions', async () => {
  const rotated: LocalImage = { ...corrected, width: original.height, height: original.width,
    orientation: { degrees: 90, status: 'manual' } };
  let calls = 0;
  const processor = createAlbumProcessor({ engine: () => ({ detectDocument: async () => null,
    rectifyDocument: async () => { throw new Error('must not crop or whiten again'); },
    rotateDocument: async uri => { assert.equal(uri, original.uri); calls++; return rotated; },
  }), remove: async () => {} });
  assert.deepEqual(await processor.rotate(original, () => true), rotated);
  assert.equal(calls, 1);
});

test('late manual rotation is discarded after the selected image changes', async () => {
  let current = true; let resolve!: (image: LocalImage) => void;
  const removed: string[] = [];
  const processor = createAlbumProcessor({ engine: () => ({ detectDocument: async () => null,
    rectifyDocument: async () => corrected,
    rotateDocument: () => new Promise(done => { resolve = done; }),
  }), remove: async uri => { removed.push(uri); } });
  const pending = processor.rotate(original, () => current);
  current = false; resolve(corrected);
  assert.equal(await pending, null);
  assert.deepEqual(removed, [corrected.uri]);
});

test('empty detection permits manual corners; bad outputs never overwrite the source', async () => {
  const removed: string[] = [];
  let output = { ...corrected, width: 0 };
  const processor = createAlbumProcessor({ engine: () => ({ detectDocument: async () => null,
    rectifyDocument: async () => output }), remove: async uri => { removed.push(uri); } });
  assert.equal(await processor.detect(original), null);
  await assert.rejects(processor.correct(original, fullImageQuad(), () => true));
  assert.deepEqual(removed, [corrected.uri]);
  output = original;
  await assert.rejects(processor.correct(original, fullImageQuad(), () => true));
  assert.equal(removed.includes(original.uri), false);
});
