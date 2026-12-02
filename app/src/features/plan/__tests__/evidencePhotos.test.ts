import assert from 'node:assert/strict';
import test from 'node:test';
import { DocumentImageError } from '../../../api/documentImages';
import type { GuidePhotoEntry } from '../../archive/guidePhotoRules';
import type { EvidenceImageRef } from '../evidenceImage';
import { evidencePhotoGroups, loadEvidencePhoto, localEvidencePhoto } from '../evidencePhotos';
import type { EvidenceView } from '../viewModel';

const now = Date.UTC(2026, 10, 28);
const image: EvidenceImageRef = {
  sourceDocumentId: 'a', sourcePage: 3, planPage: 2, maskedImageId: 'a_p03', bbox: [0, 0, 1, 1],
};
const entry: GuidePhotoEntry = {
  savedAt: now, files: ['file://a1', 'file://a2', 'file://a3', 'file://b1'],
  documents: [{ id: 'b', pages: [3] }, { id: 'a', pages: [0, 1, 2] }],
};

test('누락·재정렬된 결과 페이지 대신 문서의 원래 장 번호로 기기 사진을 찾는다', () => {
  assert.equal(localEvidencePhoto(image, entry, now), 'file://a3');
  assert.equal(localEvidencePhoto({ ...image, sourceDocumentId: 'b', sourcePage: 1 }, entry, now), 'file://b1');
});

test('문서 연결이 없거나 겹치면 순서로 추측하지 않는다', () => {
  for (const documents of [undefined, [], [{ id: 'a', pages: [0] }], [...entry.documents!, entry.documents![1]]]) {
    assert.equal(localEvidencePhoto(image, { ...entry, documents }, now), null);
  }
  assert.equal(localEvidencePhoto(null, entry, now), null);
  assert.equal(localEvidencePhoto(image, { ...entry, files: ['https://invalid', '', 'https://invalid'] }, now), null);
});

test('30일 경계부터 기기 사진을 사용하지 않는다', () => {
  const expires = now + 30 * 86400000;
  assert.equal(localEvidencePhoto(image, entry, expires - 1), 'file://a3');
  assert.equal(localEvidencePhoto(image, entry, expires), null);
  assert.equal(localEvidencePhoto(image, { ...entry, savedAt: NaN }, now), null);
});

test('근거를 원래 사진별로 묶고 서로 다른 문서의 같은 장 번호를 구분한다', () => {
  const evidence = (id: string, ref: EvidenceImageRef | null): EvidenceView => ({
    id, text: id, sourceLabel: null, image: ref, page: ref?.planPage ?? null, bbox: ref?.bbox ?? null,
  });
  const items = [evidence('e1', image), evidence('e2', { ...image, sourceDocumentId: 'b', maskedImageId: 'b_p03' }),
    evidence('e3', image), evidence('e1', image), evidence('e4', null)];
  assert.deepEqual(evidencePhotoGroups(items).map(group => group.map(item => item.id)), [['e1', 'e3'], ['e2'], ['e4']]);
});

test('유효한 기기 사진이 있으면 서버를 호출하지 않는다', async () => {
  const result = await loadEvidencePhoto(image, 'file://a3', {
    exists: async () => true, remote: async () => { throw new Error('Unexpected server request'); },
  }, new AbortController().signal);
  assert.deepEqual(result, { uri: 'file://a3', source: 'local' });
});

test('기기 파일 누락·조회 실패·보관 기록 없음은 같은 문서의 서버 사진으로 이어진다', async () => {
  for (const exists of [async () => false, async () => { throw new Error('file missing'); }]) {
    let calls = 0;
    const deps = { exists, remote: async (id: string, page: number) => {
      calls++; assert.equal(id, 'a'); assert.equal(page, 3); return 'data:image/jpeg;base64,/9j/';
    } };
    assert.equal((await loadEvidencePhoto(image, 'file://gone', deps, new AbortController().signal)).source, 'server');
    assert.equal((await loadEvidencePhoto(image, null, deps, new AbortController().signal)).source, 'server');
    assert.equal(calls, 2);
  }
});

test('서버 누락·만료·권한·통신 오류를 다른 사진으로 대체하지 않는다', async () => {
  for (const code of ['missing', 'expired', 'unauthorized', 'network', 'timeout'] as const) {
    await assert.rejects(loadEvidencePhoto(image, null, {
      exists: async () => false, remote: async () => { throw new DocumentImageError(code); },
    }, new AbortController().signal), (error: unknown) => error instanceof DocumentImageError && error.code === code);
  }
});

test('사진을 닫으면 대기 중인 기기 조회 뒤 서버 요청을 시작하지 않는다', async () => {
  const controller = new AbortController();
  await assert.rejects(loadEvidencePhoto(image, 'file://a3', {
    exists: async () => { controller.abort(); return false; },
    remote: async () => { throw new Error('Unexpected request'); },
  }, controller.signal), (error: unknown) => error instanceof DocumentImageError && error.code === 'cancelled');
});
