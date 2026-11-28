import assert from 'node:assert/strict';
import test from 'node:test';
import { DocumentImageError, documentImageMessage, fetchDocumentImage } from '../documentImages';

const SOURCE = { uri: 'https://example.invalid/api/documents/example/pages/3/image', headers: { 'X-API-Key': 'test-key' } };
const jpeg = new Uint8Array([255, 216, 255, 224, 0, 1]);
const response = () => new Response(jpeg, { headers: { 'Content-Type': 'image/jpeg' } });

test('사진은 인증 헤더를 포함해 한 번만 읽고 data URI로 돌려준다', async () => {
  let calls = 0;
  const uri = await fetchDocumentImage(SOURCE, async (url, options) => {
    calls++;
    assert.equal(url, SOURCE.uri);
    assert.deepEqual(options?.headers, SOURCE.headers);
    assert.equal(options?.cache, 'no-store');
    return response();
  });
  assert.equal(uri, `data:image/jpeg;base64,${Buffer.from(jpeg).toString('base64')}`);
  assert.equal(calls, 1);
});

test('큰 JPEG와 3바이트 경계의 Base64를 보존한다', async () => {
  for (const length of [3, 4, 5, 12287, 12288, 12289, 24578]) {
    const bytes = new Uint8Array(length).map((_, index) => index % 256);
    bytes.set([255, 216, 255]);
    const uri = await fetchDocumentImage(SOURCE, async () => new Response(bytes, { headers: { 'Content-Type': 'image/jpeg' } }));
    assert.equal(uri, `data:image/jpeg;base64,${Buffer.from(bytes).toString('base64')}`);
  }
});

test('만료·사진 없음·권한 오류는 구분하고 반복 조회를 권하지 않는다', async () => {
  for (const [status, code] of [[401, 'unauthorized'], [403, 'unauthorized'], [404, 'missing'], [410, 'expired']] as const) {
    let failure: unknown;
    try { await fetchDocumentImage(SOURCE, async () => new Response('not json', { status })); }
    catch (error) { failure = error; }
    assert.ok(failure instanceof DocumentImageError);
    assert.equal(failure.code, code);
    assert.equal(documentImageMessage(failure).retryable, false);
  }
  assert.match(documentImageMessage(new DocumentImageError('expired')).message, /보관 기간/);
});

test('서버 오류·네트워크 오류에는 사진만 다시 불러오도록 안내한다', async () => {
  for (const fetcher of [async () => new Response('{}', { status: 503 }), async () => { throw new Error('private details'); }]) {
    await assert.rejects(fetchDocumentImage(SOURCE, fetcher), error => {
      assert.ok(error instanceof DocumentImageError);
      assert.equal(documentImageMessage(error).retryable, true);
      assert.doesNotMatch(documentImageMessage(error).message, /private|분석|보내/);
      return true;
    });
  }
});

test('JPEG가 아닌 응답과 지나치게 큰 본문을 거부한다', async () => {
  for (const value of [new Response('<html/>'), new Response('{}', { headers: { 'Content-Type': 'image/jpeg' } }),
    new Response(jpeg, { headers: { 'Content-Type': 'image/jpeg', 'Content-Length': String(21 * 1024 * 1024) } })]) {
    await assert.rejects(fetchDocumentImage(SOURCE, async () => value), { code: 'invalid' });
  }
});

test('화면을 닫으면 진행 중 요청을 취소하고 늦은 응답을 반환하지 않는다', async () => {
  const controller = new AbortController();
  let requestSignal: AbortSignal | null | undefined;
  let resolve!: (value: Response) => void;
  const pending = fetchDocumentImage(SOURCE, async (_, options) => {
    requestSignal = options?.signal;
    return new Promise<Response>(done => { resolve = done; });
  }, controller.signal);
  controller.abort();
  await assert.rejects(pending, { code: 'cancelled' });
  assert.ok(requestSignal?.aborted);
  resolve(response());
  let calls = 0;
  await assert.rejects(fetchDocumentImage(SOURCE, async () => { calls++; return response(); }, controller.signal), { code: 'cancelled' });
  assert.equal(calls, 0);
});

test('응답 본문이 멈춘 경우에도 시간 제한을 적용한다', async () => {
  let requestSignal: AbortSignal | null | undefined;
  await assert.rejects(fetchDocumentImage(SOURCE, async (_, options) => {
    requestSignal = options?.signal;
    const value = response();
    value.arrayBuffer = () => new Promise(() => {});
    return value;
  }, undefined, 10), { code: 'timeout' });
  assert.ok(requestSignal?.aborted);
});
