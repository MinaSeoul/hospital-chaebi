import assert from 'node:assert/strict';
import { test } from 'node:test';
import { friendlyMessage, readApiError } from '../../../api/planErrors';

const common422 = '이전 분석 상태를 확인해야 해요. 같은 사진을 반복해서 보내지 말고 담당자에게 알려 주세요.';

test('hospital_mismatch uses the requested guidance for a real server-shaped response', () => {
    const error = readApiError({
        error_code: 'hospital_mismatch',
        message: '병원명이 서로 달라 함께 정리할 수 없어요. 병원별로 나누어 보내 주세요.',
        detail: { operation_id: 'synthetic-operation', state: 'rejected', retryable: false },
    });
    assert.equal(friendlyMessage(422, error.error_code!, error.message),
        '서로 다른 병원의 안내문이 함께 있어요. 병원별로 나누어 보내 주세요.');
    assert.deepEqual(error.detail, { operation_id: 'synthetic-operation', state: 'rejected', retryable: false });
});

test('hospital_unconfirmed uses the requested single-document guidance', () => {
    const error = readApiError({ error_code: 'hospital_unconfirmed', message: '병원이 같은지 확인할 수 없어요. 안내문을 한 장씩 보내 주세요.' });
    assert.equal(friendlyMessage(422, error.error_code!, error.message),
        "병원 이름을 확인하지 못했어요. 같은 안내문의 다음 장이면 묶어서 보내고, 다른 안내문이면 한 장씩 보내 주세요.");
});

test('ordinary validation and other 422 errors keep their existing messages', () => {
    assert.equal(friendlyMessage(422, 'http_422'), '보낼 내용이 올바르지 않아요. 안내문을 확인해 주세요.');
    for (const code of ['invalid_date', 'invalid_time', 'invalid_schedule', 'analysis_outcome_unknown']) {
        assert.equal(friendlyMessage(422, code, '합성 오류'), common422);
    }
});

test('empty or unexpected message values fall back even for known hospital codes', () => {
    for (const code of ['hospital_mismatch', 'hospital_unconfirmed']) {
        for (const message of [undefined, null, '', '  ', 42, {}, []]) {
            const error = readApiError({ error_code: code, message });
            assert.equal(friendlyMessage(422, code, error.message), common422);
        }
    }
});

test('malformed bodies cannot turn arbitrary errors into hospital guidance', () => {
    for (const body of [null, undefined, [], 'hospital_mismatch', 42]) assert.deepEqual(readApiError(body), {});
    const error = readApiError({ error_code: 422, message: null });
    assert.equal(error.error_code, undefined);
    assert.equal(error.message, undefined);
});

test('409 410 and 503 keep existing guidance regardless of hospital-like code', () => {
    assert.equal(friendlyMessage(409, 'hospital_mismatch', '合成'),
        '안내문을 처리 중이거나 확인이 필요해요. 잠시 후에도 같으면 담당자에게 알려 주세요.');
    assert.equal(friendlyMessage(410, 'hospital_unconfirmed', '合成'),
        '보관 기간이 지났거나 결과가 없어 열 수 없어요. 담당자에게 알려 주세요.');
    assert.equal(friendlyMessage(503, 'hospital_mismatch', '合成'),
        '서버에 잠시 문제가 생겼어요. 잠시 후 다시 보내 주세요.');
});
