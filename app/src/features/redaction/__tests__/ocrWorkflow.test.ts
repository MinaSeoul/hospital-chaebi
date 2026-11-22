import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import { createOcrProcessor } from '../ocrWorkflow';
import { LocalOcrError } from '../ocrReader';
import { addImages, canFinalizePages, claimPendingOcr, clearImageSession, confirmManualReview, finishPageOcr,
  getImageSession, getRedactedFiles, removePage, retryPageOcr, setPageMasks, setPagePreview } from '../sessionStore';
import type { OCRLine, RedactionMask } from '../types';
const image = (id: string) => ({ uri: `file:///work/${id}.jpg`, width: 600, height: 800 });
const lines: OCRLine[] = [{ text: 'name', frame: { x: 0, y: 0, w: 10, h: 10 }, elements: [] }];
const automatic: RedactionMask = { id: 'auto', x: 0, y: 0, width: 0.2, height: 0.1, source: 'automatic' };
const manual: RedactionMask = { ...automatic, id: 'manual', source: 'manual' };
const detect = (pages: unknown[]) => pages.map(() => [automatic]);
beforeEach(clearImageSession);
test('concurrent mounts and revisits share a single OCR pass per page', async () => {
  addImages([image('1'), image('2')]); let calls = 0; let resolve!: () => void;
  const gate = new Promise<void>(done => { resolve = done; });
  const process = createOcrProcessor(async () => { calls++; await gate; return lines; }, detect);
  const first = process(); const second = process(); assert.equal(first, second);
  resolve(); await Promise.all([first, second]); await process();
  assert.equal(calls, 2); assert.equal(getImageSession().pages[0].masks.length, 1);
});
test('failed and empty pages require explicit manual confirmation', async () => {
  addImages([image('ok'), image('empty'), image('bad')]);
  const process = createOcrProcessor(async ({ uri }) => {
    if (uri.endsWith('bad.jpg')) throw new LocalOcrError('language');
    return uri.endsWith('empty.jpg') ? [] : lines;
  }, detect);
  await process();
  const pages = getImageSession().pages;
  assert.deepEqual(pages.map(page => page.ocrStatus), ['succeeded', 'empty', 'failed']);
  assert.equal(pages[2].ocrError, 'language'); assert.equal(canFinalizePages(pages), false);
  confirmManualReview(pages[1].id); confirmManualReview(pages[2].id);
  assert.equal(canFinalizePages(getImageSession().pages), true);
});
test('retry affects only the selected page and does not discard manual masks', async () => {
  addImages([image('1'), image('2')]); let calls = 0;
  const process = createOcrProcessor(async () => ++calls === 2 ? [] : lines, detect);
  await process(); const [first, second] = getImageSession().pages;
  setPageMasks(first.id, [manual]); retryPageOcr(second.id); await process();
  assert.equal(calls, 3); assert.deepEqual(getImageSession().pages[0].masks, [manual]);
});
test('late OCR results cannot restore a removed page', async () => {
  addImages([image('1')]); const id = getImageSession().pages[0].id;
  let resolve!: (value: OCRLine[]) => void;
  const process = createOcrProcessor(() => new Promise(done => { resolve = done; }), detect);
  const job = process(); removePage(id); resolve(lines); await job;
  assert.equal(getImageSession().pages.length, 0);
});
test('new pages added during OCR are processed once', async () => {
  addImages([image('1')]); let calls = 0; let resolve!: () => void;
  const gate = new Promise<void>(done => { resolve = done; });
  const process = createOcrProcessor(async () => { calls++; await gate; return lines; }, detect);
  const job = process(); addImages([image('2')]); resolve(); await job;
  assert.equal(calls, 2); assert.ok(getImageSession().pages.every(page => page.ocrStatus === 'succeeded'));
});
test('PII detection failure is not presented as absence of private data', async () => {
  addImages([image('1')]);
  await createOcrProcessor(async () => lines, () => { throw new Error('detector'); })();
  assert.equal(getImageSession().pages[0].ocrStatus, 'failed');
  assert.equal(canFinalizePages(getImageSession().pages), false);
});
test('only current flattened previews may be exported', () => {
  addImages([image('1')]); const [page] = claimPendingOcr();
  finishPageOcr(page.id, { status: 'succeeded', lines });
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
  confirmManualReview(page.id); assert.equal(canFinalizePages(getImageSession().pages), true);
  setPageMasks(page.id, [manual]); assert.equal(canFinalizePages(getImageSession().pages), false);
});
