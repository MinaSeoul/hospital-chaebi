import assert from 'node:assert/strict';
import { test } from 'node:test';
import { planErrorInfo, planErrorKindOf } from '../planErrors';

test('만료·없음·저장 대기는 error_code로 구분하고 그 밖은 다시 시도로 둔다', () => {
  assert.equal(planErrorInfo('analysis_expired').kind, 'expired');
  assert.equal(planErrorInfo('analysis_result_missing').kind, 'expired');
  assert.equal(planErrorInfo('http_404').kind, 'missing');
  assert.equal(planErrorInfo('not_found').kind, 'missing');
  assert.equal(planErrorInfo('result_persistence_pending').kind, 'saving');
  assert.equal(planErrorInfo('service_unavailable').kind, 'retry');
  assert.equal(planErrorInfo('http_500').kind, 'retry');
  assert.equal(planErrorInfo(null).kind, 'retry');
});

test('문구에서 종류를 되찾을 수 있다', () => {
  for (const code of ['analysis_expired', 'http_404', 'result_persistence_pending', 'timeout']) {
    const info = planErrorInfo(code);
    assert.equal(planErrorKindOf(info.message), info.kind);
  }
  assert.equal(planErrorKindOf(null), 'retry');
});
