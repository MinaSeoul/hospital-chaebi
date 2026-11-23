import assert from 'node:assert/strict';
import { test } from 'node:test';
import { CaptureError, createCaptureService } from '../captureWorkflow';
import type { CaptureDependencies } from '../types';
function setup(overrides: Partial<CaptureDependencies> = {}) {
  const removed: string[] = [];
  const prepared: string[] = [];
  const service = createCaptureService({
    checkAvailability: async () => ({ available: true, message: '' }),
    scan: async () => ({ status: 'success', images: ['file:///scan/1.jpg', 'file:///scan/2.jpg'] }),
    prepareImage: async uri => { prepared.push(uri); return { uri: uri.replace('/scan/', '/work/'), width: 600, height: 800 }; },
    removeScanFile: async uri => { removed.push(uri); }, ...overrides,
  });
  return { service, removed, prepared };
}
test('copies scanner images in order and removes only scanner files', async () => {
  const { service, removed, prepared } = setup();
  const result = await service.capture();
  assert.equal(result.status, 'completed');
  assert.deepEqual(prepared, removed);
  assert.deepEqual(result.pages.map(page => page.uri), ['file:///work/1.jpg', 'file:///work/2.jpg']);
});

test('camera scanning passes the remaining page limit and preserves page order', async () => {
  const calls: unknown[] = [];
  const { service, removed, prepared } = setup({ scan: async maxPages => {
    calls.push(maxPages);
    return { status: 'success', images: ['file:///scan/2.jpg', 'file:///scan/1.jpg'] };
  } });
  const result = await service.capture(2);
  assert.deepEqual(calls, [2]);
  assert.equal(result.status, 'completed');
  assert.deepEqual(result.pages.map(page => page.uri), ['file:///work/2.jpg', 'file:///work/1.jpg']);
  assert.deepEqual(prepared, removed);
});

test('cancellation adds no pages and leaves the next camera scan available', async () => {
  let cancelledOnce = false;
  const { service, removed, prepared } = setup({ scan: async () => {
    if (!cancelledOnce) { cancelledOnce = true; return { status: 'cancel', images: [] }; }
    return { status: 'success', images: ['file:///scan/camera.jpg'] };
  } });
  const cancelled = await service.capture(3);
  assert.equal(cancelled.status, 'cancelled');
  assert.deepEqual(cancelled.pages, []);
  assert.deepEqual(prepared, []);
  assert.deepEqual(removed, []);
  assert.equal((await service.capture(1)).status, 'completed');
});
test('preserves successful pages on partial import failure', async () => {
  const { service, removed } = setup({ prepareImage: async uri => {
    if (uri.endsWith('1.jpg')) throw new Error('copy');
    return { uri: 'file:///work/2.jpg', width: 600, height: 800 };
  } });
  const result = await service.capture();
  assert.equal(result.status, 'partial'); assert.deepEqual(result.failedPages, [1]);
  assert.equal(result.pages.length, 1); assert.equal(removed.length, 2);
});
test('all failed imports still release scanner files', async () => {
  const { service, removed } = setup({ prepareImage: async () => { throw new Error('copy'); } });
  assert.equal((await service.capture()).status, 'failed'); assert.equal(removed.length, 2);
});
test('cancellation does not prepare images but releases returned scanner files', async () => {
  const { service, removed, prepared } = setup({ scan: async () => ({ status: 'cancel', images: ['file:///scan/1.jpg'] }) });
  assert.equal((await service.capture()).status, 'cancelled');
  assert.equal(prepared.length, 0); assert.equal(removed.length, 1);
});
test('unavailable scanner is not called', async () => {
  const { service } = setup({ checkAvailability: async () => ({ available: false, message: 'unavailable' }), scan: async () => { throw new Error('called'); } });
  await assert.rejects(service.capture(), /unavailable/);
});
test('excess pages are cleaned up before rejecting', async () => {
  const { service, removed, prepared } = setup();
  await assert.rejects(service.capture(1), CaptureError);
  assert.equal(removed.length, 2); assert.equal(prepared.length, 0);
});
test('cleanup errors do not discard a successful working copy', async () => {
  const { service } = setup({ removeScanFile: async () => { throw new Error('locked'); } });
  const result = await service.capture();
  assert.equal(result.pages.length, 2); assert.equal(result.cleanupFailures, 2);
});
test('cleanup errors are attached to a capture error', async () => {
  const { service } = setup({ removeScanFile: async () => { throw new Error('locked'); } });
  await assert.rejects(service.capture(1), error => error instanceof CaptureError && error.cleanupFailures === 2);
});
test('double press is rejected and the scanner can be used after failure', async () => {
  let release!: () => void;
  const wait = new Promise<void>(resolve => { release = resolve; });
  const { service } = setup({ scan: async () => { await wait; throw new Error('cancelled'); } });
  const first = service.capture(5);
  await assert.rejects(service.capture()); release(); await assert.rejects(first, /cancelled/);
  await assert.rejects(service.capture(), /cancelled/);
});
test('invalid page limits are rejected before scanning', async () => {
  const { service } = setup({ scan: async () => { throw new Error('called'); } });
  for (const count of [0, 6, 1.5, NaN]) await assert.rejects(service.capture(count), /1~5/);
});
