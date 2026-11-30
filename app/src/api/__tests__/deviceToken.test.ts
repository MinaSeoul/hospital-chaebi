import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createDeviceCredentialManager, credentialHeaders, DeviceTokenError, type DeviceRequestContext } from '../deviceTokenCore';
import { mayAutoRecoverPersistence, mayUserRetry, pollOperation, recoveryAuth, recoveryMessage, type RecoveryRecord } from '../requestRecovery';

function storage(seed = 1) {
  let raw: string | null = null;
  let writes = 0;
  let generations = 0;
  return {
    read: async () => raw,
    write: async (value: string) => { writes++; raw = value; },
    randomBytes: async (count: number) => { generations++; return new Uint8Array(count).fill(seed); },
    stats: () => ({ raw, writes, generations }),
  };
}

test('parallel first requests share a persisted credential, and restart reuses it', async () => {
  const deps = storage();
  const manager = createDeviceCredentialManager(deps);
  const credentials = await Promise.all(Array.from({ length: 8 }, () => manager.get()));
  assert.ok(credentials.every(value => value === credentials[0]));
  assert.equal(deps.stats().writes, 1);
  assert.match(credentials[0].token, /^[0-9a-f]{64}$/);
  assert.match(credentials[0].id, /^[0-9a-f]{32}$/);
  assert.deepEqual(await createDeviceCredentialManager(deps).get(), credentials[0]);
  assert.equal(deps.stats().generations, 1);
});

test('headers wait for secure storage to finish', async () => {
  const deps = storage();
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  const manager = createDeviceCredentialManager({ ...deps, write: async value => { await gate; await deps.write(value); } });
  let ready = false;
  const headers = credentialHeaders(undefined, manager.get, true).then(value => { ready = true; return value; });
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(ready, false);
  release();
  assert.equal((await headers)['X-Device-Token'], (await manager.get()).token);
});

test('storage failures expose no private error text and can be retried', async () => {
  const deps = storage();
  let fail = true;
  const manager = createDeviceCredentialManager({ ...deps, read: () => {
    if (fail) throw new Error('private-token-value');
    return deps.read();
  } });
  await assert.rejects(manager.get(), error => error instanceof DeviceTokenError
    && error.code === 'device_token_unavailable' && !error.message.includes('private-token-value'));
  fail = false;
  await manager.get();
  assert.equal(deps.stats().writes, 1);
});

test('failed persistence never returns a usable credential', async () => {
  const deps = storage();
  const manager = createDeviceCredentialManager({ ...deps, write: async () => { throw new Error('secret'); } });
  await assert.rejects(credentialHeaders(undefined, manager.get, true), { code: 'device_token_unavailable' });
  assert.equal(deps.stats().raw, null);
});

test('corrupt storage is not silently replaced with another identity', async () => {
  const deps = storage();
  await deps.write('{invalid');
  await assert.rejects(createDeviceCredentialManager(deps).get(), { code: 'device_token_unavailable' });
  assert.equal(deps.stats().generations, 0);
});

test('another device or lost storage cannot resume with a replacement token', async () => {
  const first = await createDeviceCredentialManager(storage(1)).get();
  const replacement = createDeviceCredentialManager(storage(2));
  const context: DeviceRequestContext = { mode: 'device', credentialId: first.id };
  await assert.rejects(credentialHeaders(context, replacement.get, true), { code: 'device_token_lost' });
  assert.notEqual((await replacement.get()).token, first.token);
});

test('legacy recovery sends no token, never accesses secure storage, and obeys policy', async () => {
  const get = async () => { throw new Error('must not load token'); };
  assert.deepEqual(await credentialHeaders({ mode: 'legacy' }, get, true), {});
  await assert.rejects(credentialHeaders({ mode: 'legacy' }, get, false), { code: 'legacy_recovery_disabled' });
});

test('malformed recovery identity fails before credential access', async () => {
  const get = async () => { throw new Error('must not load token'); };
  for (const context of [{ mode: 'unknown' }, { mode: 'device', credentialId: '' }])
    await assert.rejects(credentialHeaders(context as DeviceRequestContext, get, true), { code: 'device_token_lost' });
});

test('polling stops on credential loss without treating it as a transient network failure', async () => {
  let calls = 0;
  const result = await pollOperation(0, async () => {
    calls++;
    throw new DeviceTokenError('device_token_lost');
  }, { now: () => 1, wait: async () => {} });
  assert.equal(result.reason, 'http');
  assert.equal(calls, 1);
});

test('recovery stores a non-authenticating ID and blocks retries after identity loss', async () => {
  const credential = await createDeviceCredentialManager(storage()).get();
  const record: RecoveryRecord = {
    id: 'request', kind: 'plan', startedAt: 0, expiresAt: 1, operationId: 'operation', resultId: null,
    state: 'retryable', errorCode: null, persistingAutoRetries: 0, userRetries: 0, consecutiveGetFailures: 0,
  };
  assert.deepEqual(recoveryAuth(record), { mode: 'legacy' });
  record.deviceAuth = { mode: 'device', credentialId: credential.id };
  assert.deepEqual(recoveryAuth(JSON.parse(JSON.stringify(record))), record.deviceAuth);
  assert.ok(!JSON.stringify(record).includes(credential.token));
  for (const errorCode of ['device_token_lost', 'legacy_recovery_disabled', 'legacy_recovery_unavailable']) {
    assert.equal(mayUserRetry({ ...record, errorCode }), false);
    assert.equal(mayAutoRecoverPersistence({ ...record, state: 'persisting', errorCode }), false);
    assert.match(recoveryMessage(errorCode, 'retryable')!, /다시 등록/);
  }
});
