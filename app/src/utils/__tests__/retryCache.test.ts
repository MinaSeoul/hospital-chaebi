import assert from 'node:assert/strict';
import test from 'node:test';
import { RetryCache } from '../retryCache';
import { candidateReadiness } from '../../features/plan/candidateReadiness';

test('a failed plan recovers after cooldown without dropping competing schedules', async () => {
  let now = 0, calls = 0;
  let finish!: (value: string) => void;
  const cache = new RetryCache<string>(async () => {
    if (++calls === 1) throw { code: 'network' };
    return new Promise(resolve => { finish = resolve; });
  }, () => now);
  await cache.ensure('p');
  assert.equal(candidateReadiness(['p'], cache.values).incomplete, true);
  await cache.ensure('p', true);
  assert.equal(calls, 1);
  now = 30_000;
  const first = cache.ensure('p');
  const duplicate = cache.ensure('p');
  assert.equal(first, duplicate);
  await Promise.resolve();
  assert.equal(candidateReadiness(['p'], cache.values).incomplete, true);
  finish('restored');
  await first;
  assert.equal(cache.values.get('p'), 'restored');
  assert.equal(candidateReadiness(['p'], cache.values).incomplete, false);
  await cache.ensure('p');
  assert.equal(calls, 2);
});

test('automatic retries stop after three attempts; explicit retry respects cooldown', async () => {
  let now = 0, calls = 0;
  const cache = new RetryCache(async () => { calls++; throw { status: 503 }; }, () => now);
  for (let attempt = 0; attempt < 5; attempt++) { await cache.ensure('x'); now += 30_000; }
  assert.equal(calls, 3);
  await cache.ensure('x', true);
  await cache.ensure('x', true);
  assert.equal(calls, 4);
});

test('missing, expired, forbidden and invalid responses are not retried', async () => {
  for (const error of [{ status: 404 }, { status: 410 }, { status: 401 }, { status: 403 },
    { status: 422 }, { code: 'bad_response' }]) {
    let calls = 0, now = 0;
    const cache = new RetryCache(async () => { calls++; throw error; }, () => now);
    await cache.ensure('x'); now = 90_000;
    await cache.ensure('x', true);
    assert.equal(calls, 1);
  }
});
