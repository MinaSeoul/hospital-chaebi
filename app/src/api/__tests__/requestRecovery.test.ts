import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  MAX_USER_RETRIES,
  isOperationErrorDetail,
  mayAutoResumeAfterRunning,
  mayUserRetry,
  nextPollDelayMs,
  pollOperation,
  type OperationStatus,
  type RecoveryRecord,
} from '../requestRecovery';

const record = (overrides: Partial<RecoveryRecord> = {}): RecoveryRecord => ({
  id: 'one', kind: 'plan', startedAt: 0, expiresAt: 1, operationId: 'plan_a', resultId: null,
  state: 'retryable', errorCode: null, persistingAutoRetries: 0, userRetries: 0,
  consecutiveGetFailures: 0, documentIds: ['doc'], ...overrides,
});

const status = (state: OperationStatus['state']): OperationStatus => ({
  operation_id: 'plan_a', result_id: state === 'completed' ? 'result' : null,
  created_at: '', updated_at: '', expires_at: null, state, retryable: state === 'retryable',
  requires_reconciliation: false,
});

test('poll delays are 2 seconds, 3 seconds, then 5 seconds', () => {
  assert.deepEqual([0, 1, 2, 9].map(nextPollDelayMs), [2000, 3000, 5000, 5000]);
});

test('operation errors require an object detail with operation fields', () => {
  assert.equal(isOperationErrorDetail([]), false);
  assert.equal(isOperationErrorDetail({ operation_id: 'plan_a', state: 'calling', retryable: false }), true);
});

test('user retry is limited to three and only allowed in retryable state', () => {
  assert.equal(mayUserRetry(record({ userRetries: MAX_USER_RETRIES - 1 })), true);
  assert.equal(mayUserRetry(record({ userRetries: MAX_USER_RETRIES })), false);
  assert.equal(mayUserRetry(record({ state: 'calling' })), false);
});

test('a running request that ends retryable resumes automatically only once', () => {
  assert.equal(mayAutoResumeAfterRunning(record(), status('retryable')), true);
  assert.equal(mayAutoResumeAfterRunning(record({ runningAutoResumes: 1 }), status('retryable')), false);
  assert.equal(mayAutoResumeAfterRunning(record(), status('uncertain')), false);
  assert.equal(mayAutoResumeAfterRunning(record(), { ...status('retryable'), retryable: false }), false);
});

test('polling resets failures after a successful status and stops on completed', async () => {
  const responses: Array<OperationStatus | Error> = [new Error('offline'), status('calling'), new Error('offline'), status('completed')];
  const result = await pollOperation(0, async () => {
    const response = responses.shift()!;
    if (response instanceof Error) throw response;
    return response;
  }, { now: () => 1, wait: async () => {} });
  assert.equal(result.reason, 'status');
  if (result.reason === 'status') assert.equal(result.status.state, 'completed');
});

test('polling stops after three consecutive network failures', async () => {
  const result = await pollOperation(0, async () => { throw new Error('offline'); }, { now: () => 1, wait: async () => {} });
  assert.equal(result.reason, 'network');
});

test('explicit HTTP errors are not retried as network failures', async () => {
  const error = Object.assign(new Error('gone'), { status: 410 });
  const result = await pollOperation(0, async () => { throw error; }, { now: () => 1, wait: async () => {} });
  assert.equal(result.reason, 'http');
});
