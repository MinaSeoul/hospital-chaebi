import assert from 'node:assert/strict';
import { test } from 'node:test';

import type { PlainGuide } from '../../../api/plainGuideCore';
import { createPlainToggle, hasEasyDifference, type PlainState } from '../plainToggle';

function deferred() {
  let resolve!: (value: ReadonlyMap<string, PlainGuide>) => void;
  let reject!: (error: Error) => void;
  const promise = new Promise<ReadonlyMap<string, PlainGuide>>((ok, fail) => {
    resolve = ok;
    reject = fail;
  });
  return { promise, resolve, reject };
}

const guides: ReadonlyMap<string, PlainGuide> = new Map([['i1', { plainText: '물은 조금 드셔도 돼요.', reason: null }]]);

function setup() {
  const pending: ReturnType<typeof deferred>[] = [];
  const seen: PlainState[] = [];
  const toggle = createPlainToggle(() => {
    const next = deferred();
    pending.push(next);
    return next.promise;
  }, (state) => seen.push(state));
  return { toggle, pending, seen };
}

test('easy, then original, then a late response keeps the original', async () => {
  const { toggle, pending, seen } = setup();
  const request = toggle.showEasy();
  assert.equal(toggle.state().status, 'loading');
  toggle.showOriginal();
  assert.equal(toggle.state().status, 'off');
  pending[0].resolve(guides);
  await request;
  assert.deepEqual(toggle.state(), { status: 'off', guides: null });
  assert.deepEqual(seen.map((s) => s.status), ['loading', 'off']);
});

test('a late failure after choosing the original does not show an error', async () => {
  const { toggle, pending } = setup();
  const request = toggle.showEasy();
  toggle.showOriginal();
  pending[0].reject(new Error('timeout'));
  await request;
  assert.equal(toggle.state().status, 'off');
});

test('only the latest request is shown after switching back to easy', async () => {
  const { toggle, pending } = setup();
  const first = toggle.showEasy();
  toggle.showOriginal();
  const second = toggle.showEasy();
  const latest = new Map([['i1', { plainText: '최신 결과', reason: null }]]);
  pending[1].resolve(latest);
  await second;
  pending[0].resolve(guides);
  await first;
  assert.equal(toggle.state().status, 'on');
  assert.equal(toggle.state().guides, latest);
});

test('a response that arrives while easy is still chosen is shown', async () => {
  const { toggle, pending } = setup();
  const request = toggle.showEasy();
  toggle.showEasy();
  pending[0].resolve(guides);
  await request;
  assert.deepEqual(toggle.state(), { status: 'on', guides });
  assert.equal(pending.length, 1);
});

test('the easy tab is offered until prefetched guides show no real change', () => {
  assert.equal(hasEasyDifference(null), null);
  assert.equal(hasEasyDifference(new Map([['i1', { plainText: null, reason: 'same_as_original' }],
    ['i2', { plainText: null, reason: 'numbers_changed' }]])), false);
  assert.equal(hasEasyDifference(new Map([['i1', { plainText: null, reason: 'same_as_original' }],
    ['i2', { plainText: '물은 조금 드셔도 돼요.', reason: null }]])), true);
});
