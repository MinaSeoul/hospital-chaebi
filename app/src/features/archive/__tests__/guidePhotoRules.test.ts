import assert from 'node:assert/strict';
import { test } from 'node:test';
import { daysLeft, decodeBoxes, encodeBoxes, expiresAt, isExpired, parseIndex, photoIndexFor, serverPhotoExpiry, splitExpired } from '../guidePhotoRules';

const DAY = 24 * 60 * 60 * 1000;
const t0 = Date.UTC(2026, 10, 1, 3);

test('서버 만료일은 30일보다 긴 기한과 정확한 경계를 보존한다', () => {
  const retention = { policy: 'event_date_30d_v1', expires_at: new Date(t0 + 100 * DAY).toISOString() };
  const entry = { savedAt: t0, files: ['a'], expiresAt: serverPhotoExpiry(retention) };
  assert.equal(isExpired(entry, t0 + 40 * DAY), false);
  assert.equal(isExpired(entry, t0 + 100 * DAY), true);
  assert.deepEqual(parseIndex(JSON.stringify({ a: entry })), { a: entry });
  assert.equal(expiresAt(entry), t0 + 100 * DAY);
});

test('잘못된 서버 기한·알 수 없는 정책은 기존 30일 규칙을 유지한다', () => {
  assert.equal(serverPhotoExpiry({ policy: 'event_date_30d_v1', expires_at: 'bad' }), undefined);
  assert.equal(serverPhotoExpiry({ policy: 'unknown', expires_at: new Date(t0).toISOString() }), undefined);
  assert.equal(expiresAt({ savedAt: t0, files: [], expiresAt: NaN }), t0 + 30 * DAY);
});

test('30일이 지나면 만료된다', () => {
  const entry = { savedAt: t0, files: ['a'] };
  assert.equal(isExpired(entry, t0 + 29 * DAY), false);
  assert.equal(isExpired(entry, t0 + 30 * DAY), true);
});

test('남은 날 수를 센다', () => {
  const entry = { savedAt: t0, files: [] };
  assert.equal(daysLeft(entry, t0), 29);
  assert.equal(daysLeft(entry, t0 + 29 * DAY + 1), 0);
  assert.equal(daysLeft(entry, t0 + 40 * DAY), 0);
});

test('만료된 항목을 골라낸다', () => {
  const { keep, expired } = splitExpired({ old: { savedAt: t0 - 31 * DAY, files: [] }, fresh: { savedAt: t0, files: ['x'] } }, t0);
  assert.deepEqual(expired, ['old']);
  assert.deepEqual(Object.keys(keep), ['fresh']);
});

test('저장 파일이 깨져 있으면 빈 목록, 잘못된 항목은 버린다', () => {
  assert.deepEqual(parseIndex('{oops'), {});
  assert.deepEqual(parseIndex(null), {});
  assert.deepEqual(parseIndex(JSON.stringify({ a: { savedAt: 1, files: ['f'] }, b: { savedAt: 'x', files: [] }, c: null })),
    { a: { savedAt: 1, files: ['f'] } });
});

test('근거의 장을 보관한 사진 번호로 찾는다', () => {
  // 사진 4장을 두 문서로 보냄: 문서 A = 사진 0,1 / 문서 B = 사진 2,3
  const entry = { savedAt: t0, files: ['0', '1', '2', '3'], documents: [{ id: 'docA', pages: [0, 1] }, { id: 'docB', pages: [2, 3] }] };
  const planPages = [
    { number: 1, masked_image_id: 'docB_p01' },
    { number: 2, masked_image_id: 'docB_p02' },
    { number: 3, masked_image_id: 'docA_p01' },
  ];
  assert.equal(photoIndexFor(entry, planPages, 1), 2);
  assert.equal(photoIndexFor(entry, planPages, 2), 3);
  assert.equal(photoIndexFor(entry, planPages, 3), 0);
});

test('문서 정보가 없으면 결과의 장 순서를 쓰고, 범위를 벗어나면 null', () => {
  const entry = { savedAt: t0, files: ['0', '1'] };
  assert.equal(photoIndexFor(entry, [{ number: 1, masked_image_id: 'x_p01' }, { number: 2, masked_image_id: 'x_p02' }], 2), 1);
  assert.equal(photoIndexFor(entry, [], 1), 0);
  assert.equal(photoIndexFor(entry, [], 5), null);
});

test('사진 안 위치 상자를 주소용 글자로 바꾸고 되돌린다', () => {
  const text = encodeBoxes([[0.1, 0.2, 0.5, 0.3], [0.5, 0.5, 0.4, 0.6], null, [0, 0, 1.2, 1]]);
  assert.equal(text, '0.1,0.2,0.5,0.3');
  assert.deepEqual(decodeBoxes(text), [[0.1, 0.2, 0.5, 0.3]]);
  assert.deepEqual(decodeBoxes('a,b;0,0,1,1'), [[0, 0, 1, 1]]);
  assert.deepEqual(decodeBoxes(undefined), []);
});
