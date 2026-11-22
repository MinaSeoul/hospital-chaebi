import assert from 'node:assert/strict';
import { test } from 'node:test';
import { RequestTimeoutError, withTimeout } from '../withTimeout';

test('a completed request is not aborted after its deadline', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  let requestSignal!: AbortSignal;
  assert.equal(await withTimeout(async signal => { requestSignal = signal; return 'ok'; }, 100), 'ok');
  t.mock.timers.tick(200);
  assert.equal(requestSignal.aborted, false);
});
test('a stalled request is aborted and released even if its operation ignores cancellation', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  let cancelled = false;
  const request = withTimeout(signal => {
    signal.addEventListener('abort', () => { cancelled = true; });
    return new Promise<void>(() => {});
  }, 100);
  await Promise.resolve();
  const rejected = assert.rejects(request, RequestTimeoutError);
  t.mock.timers.tick(100);
  await rejected;
  assert.equal(cancelled, true);
});
test('a response whose body stalls still times out', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  let receivedHeaders = false;
  const request = withTimeout(async () => {
    await Promise.resolve();
    receivedHeaders = true;
    return new Promise<void>(() => {});
  }, 100);
  await Promise.resolve(); await Promise.resolve();
  assert.equal(receivedHeaders, true);
  const rejected = assert.rejects(request, RequestTimeoutError);
  t.mock.timers.tick(100);
  await rejected;
});
test('request failures retain the original error and clear the timer', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const original = new Error('unavailable'); let requestSignal!: AbortSignal;
  await assert.rejects(withTimeout(async signal => { requestSignal = signal; throw original; }, 100), error => error === original);
  t.mock.timers.tick(100); assert.equal(requestSignal.aborted, false);
});
