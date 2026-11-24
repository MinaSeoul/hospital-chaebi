import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import { createOcrProcessor } from '../ocrWorkflow';
import { LocalOcrError } from '../ocrReader';
import { LocalBarcodeError } from '../barcodeReader';
import { addImages, canFinalizePages, claimPendingOcr, clearImageSession, confirmManualReview, finishPageOcr,
  getImageSession, getRedactedFiles, removePage, retryPageOcr, retryPageBarcodes, setPageMasks, setPagePreview,
  claimPendingBarcodes, finishPageBarcodes } from '../sessionStore';
import type { OCRLine, RedactionMask, NormalizedRect } from '../types';
const image = (id: string) => ({ uri: `file:///work/${id}.jpg`, width: 600, height: 800 });
const lines: OCRLine[] = [{ text: 'name', frame: { x: 0, y: 0, w: 10, h: 10 }, elements: [] }];
const automatic: RedactionMask = { id: 'auto', x: 0, y: 0, width: 0.2, height: 0.1, source: 'automatic' };
const manual: RedactionMask = { ...automatic, id: 'manual', source: 'manual' };
const detect = (pages: unknown[]) => pages.map(() => [automatic]);
const noBarcodes = async (): Promise<NormalizedRect[]> => [];
const barcode: NormalizedRect = { id: 'barcode-1', x: 0.7, y: 0.6, width: 0.2, height: 0.2, source: 'automatic', reason: 'QR코드' };
beforeEach(clearImageSession);
test('concurrent mounts and revisits share a single OCR pass per page', async () => {
  addImages([image('1'), image('2')]); let calls = 0; let resolve!: () => void;
  const gate = new Promise<void>(done => { resolve = done; });
  let barcodeCalls = 0;
  const process = createOcrProcessor(async () => { calls++; await gate; return lines; }, detect, async () => { barcodeCalls++; return [barcode]; });
  const first = process(); const second = process(); assert.equal(first, second);
  resolve(); await Promise.all([first, second]); await process();
  assert.equal(calls, 2); assert.equal(barcodeCalls, 2);
  assert.deepEqual(getImageSession().pages[0].masks, [automatic, barcode]);
});
test('failed and empty pages require explicit manual confirmation', async () => {
  addImages([image('ok'), image('empty'), image('bad')]);
  const process = createOcrProcessor(async ({ uri }) => {
    if (uri.endsWith('bad.jpg')) throw new LocalOcrError('language');
    return uri.endsWith('empty.jpg') ? [] : lines;
  }, detect, noBarcodes);
  await process();
  const pages = getImageSession().pages;
  assert.deepEqual(pages.map(page => page.ocrStatus), ['succeeded', 'empty', 'failed']);
  assert.equal(pages[2].ocrError, 'language'); assert.equal(canFinalizePages(pages), false);
  confirmManualReview(pages[1].id); confirmManualReview(pages[2].id);
  assert.equal(canFinalizePages(getImageSession().pages), true);
});
test('retry affects only the selected page and does not discard manual masks', async () => {
  addImages([image('1'), image('2')]); let calls = 0;
  const process = createOcrProcessor(async () => ++calls === 2 ? [] : lines, detect, noBarcodes);
  await process(); const [first, second] = getImageSession().pages;
  setPageMasks(first.id, [manual]); retryPageOcr(second.id); await process();
  assert.equal(calls, 3); assert.deepEqual(getImageSession().pages[0].masks, [manual]);
});
test('late OCR results cannot restore a removed page', async () => {
  addImages([image('1')]); const id = getImageSession().pages[0].id;
  let resolve!: (value: OCRLine[]) => void;
  const process = createOcrProcessor(() => new Promise(done => { resolve = done; }), detect, noBarcodes);
  const job = process(); removePage(id); resolve(lines); await job;
  assert.equal(getImageSession().pages.length, 0);
});
test('new pages added during OCR are processed once', async () => {
  addImages([image('1')]); let calls = 0; let resolve!: () => void;
  const gate = new Promise<void>(done => { resolve = done; });
  const process = createOcrProcessor(async () => { calls++; await gate; return lines; }, detect, noBarcodes);
  const job = process(); addImages([image('2')]); resolve(); await job;
  assert.equal(calls, 2); assert.ok(getImageSession().pages.every(page => page.ocrStatus === 'succeeded'));
});
test('PII detection failure is not presented as absence of private data', async () => {
  addImages([image('1')]);
  await createOcrProcessor(async () => lines, () => { throw new Error('detector'); }, async () => [barcode])();
  assert.equal(getImageSession().pages[0].ocrStatus, 'failed');
  assert.equal(canFinalizePages(getImageSession().pages), false);
  assert.deepEqual(getImageSession().pages[0].masks, [barcode]);
});
test('only current flattened previews may be exported', () => {
  addImages([image('1')]); const [page] = claimPendingOcr();
  finishPageOcr(page.id, { status: 'succeeded', lines });
  claimPendingBarcodes(); finishPageBarcodes(page.id, { status: 'succeeded', masks: [] });
  assert.throws(() => getRedactedFiles(getImageSession().pages));
  setPagePreview(page.id, page.source.uri, 0);
  assert.throws(() => getRedactedFiles(getImageSession().pages));
  assert.equal(setPagePreview(page.id, 'file:///work/redacted.jpg', 0), true);
  assert.deepEqual(getRedactedFiles(getImageSession().pages), ['file:///work/redacted.jpg']);
  setPageMasks(page.id, [manual]);
  assert.throws(() => getRedactedFiles(getImageSession().pages));
  assert.equal(setPagePreview(page.id, 'file:///work/stale.jpg', 0), false);
  assert.equal(setPagePreview(page.id, 'file:///work/current.jpg', 1), true);
});
test('manual edits invalidate confirmation for unreadable pages', () => {
  addImages([image('1')]); const [page] = claimPendingOcr(); finishPageOcr(page.id, { status: 'empty' });
  claimPendingBarcodes(); finishPageBarcodes(page.id, { status: 'succeeded', masks: [] });
  confirmManualReview(page.id); assert.equal(canFinalizePages(getImageSession().pages), true);
  setPageMasks(page.id, [manual]); assert.equal(canFinalizePages(getImageSession().pages), false);
});

test('barcodes survive empty or failed text recognition', async () => {
  addImages([image('empty'), image('bad')]);
  const process = createOcrProcessor(async ({ uri }) => {
    if (uri.endsWith('bad.jpg')) throw new LocalOcrError('recognition');
    return [];
  }, detect, async () => [barcode]);
  await process();
  for (const page of getImageSession().pages) {
    assert.equal(page.barcodeStatus, 'succeeded');
    assert.deepEqual(page.masks, [barcode]);
    assert.equal(canFinalizePages([page]), false);
    confirmManualReview(page.id);
  }
  assert.equal(canFinalizePages(getImageSession().pages), true);
});

test('barcode failure preserves text masks but requires review, retry does not run OCR again', async () => {
  addImages([image('1')]); let ocrCalls = 0; let barcodeCalls = 0;
  const process = createOcrProcessor(async () => { ocrCalls++; return lines; }, detect, async () => {
    if (++barcodeCalls === 1) throw new LocalBarcodeError('module');
    return [barcode];
  });
  await process(); const page = getImageSession().pages[0];
  assert.equal(page.barcodeStatus, 'failed'); assert.equal(page.barcodeError, 'module');
  assert.deepEqual(page.masks, [automatic]); assert.equal(canFinalizePages([page]), false);
  setPageMasks(page.id, [automatic, manual]); confirmManualReview(page.id);
  assert.equal(canFinalizePages(getImageSession().pages), true);
  setPagePreview(page.id, 'file:///work/old-preview.jpg', getImageSession().pages[0].maskRevision);
  retryPageBarcodes(page.id); assert.equal(canFinalizePages(getImageSession().pages), false);
  await process();
  assert.equal(ocrCalls, 1); assert.equal(barcodeCalls, 2);
  assert.deepEqual(getImageSession().pages[0].masks, [automatic, manual, barcode]);
  assert.throws(() => getRedactedFiles(getImageSession().pages));
});

test('deleted barcode masks and manual strokes survive adding another page', async () => {
  addImages([image('1')]); let barcodeCalls = 0;
  const process = createOcrProcessor(async () => lines, detect, async () => { barcodeCalls++; return [barcode]; });
  await process(); const first = getImageSession().pages[0];
  setPageMasks(first.id, [automatic, manual]);
  addImages([image('2')]); await process();
  assert.equal(barcodeCalls, 2);
  assert.deepEqual(getImageSession().pages[0].masks, [automatic, manual]);
  assert.deepEqual(getImageSession().pages[1].masks, [automatic, barcode]);
});

test('pending code detection cannot be bypassed by manual confirmation or a preview', async () => {
  addImages([image('1')]); const [page] = claimPendingOcr();
  finishPageOcr(page.id, { status: 'succeeded', lines });
  confirmManualReview(page.id);
  assert.equal(canFinalizePages(getImageSession().pages), false);
  assert.equal(setPagePreview(page.id, 'file:///work/premature.jpg', 0), false);
  claimPendingBarcodes(); finishPageBarcodes(page.id, { status: 'succeeded', masks: [] });
  assert.equal(canFinalizePages(getImageSession().pages), true);
});

test('late barcode results do not restore a discarded session', async () => {
  addImages([image('1')]); let resolve!: (masks: NormalizedRect[]) => void;
  const process = createOcrProcessor(async () => lines, detect, () => new Promise(done => { resolve = done; }));
  const pending = process();
  await Promise.resolve();
  clearImageSession(); resolve([barcode]); await pending;
  assert.equal(getImageSession().pages.length, 0);
});
