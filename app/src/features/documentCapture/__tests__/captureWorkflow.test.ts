import assert from 'node:assert/strict';
import { test } from 'node:test';
import { CaptureError, createCaptureService, toPixelRect } from '../captureWorkflow';
import type { CaptureDependencies, LocalOcrPage } from '../types';

function page(id: string): LocalOcrPage {
  return {
    schemaVersion: '1.0', pageId: id, origin: 'device', privacyStatus: 'unredacted',
    coordinateSpace: 'normalized-top-left', languages: ['ko-KR'],
    image: { uri: `file:///cache/${id}.png`, width: 900, height: 1200, mimeType: 'image/png' },
    lines: [],
  };
}

function setup(overrides: Partial<CaptureDependencies> = {}) {
  const removed: string[] = [];
  const released: string[] = [];
  const deps: CaptureDependencies = {
    checkAvailability: async () => ({ available: true, message: '' }),
    scan: async () => ({ status: 'success', images: ['file:///scan/1.jpg', 'file:///scan/2.jpg'] }),
    recognize: async uri => page(uri.endsWith('1.jpg') ? 'page-1' : 'page-2'),
    removeScanFile: async uri => { removed.push(uri); },
    releasePage: async id => { released.push(id); },
    ...overrides,
  };
  return { service: createCaptureService(deps), removed, released };
}

test('네이티브 모듈이 없으면 스캐너를 호출하지 않는다', async () => {
  const { service } = setup({
    checkAvailability: async () => ({ available: false, message: '개발 빌드 필요' }),
    scan: async () => { assert.fail('스캐너 호출'); },
  });
  await assert.rejects(service.capture(), /개발 빌드 필요/);
});

test('여러 장을 순서대로 인식하고 스캐너 임시 파일을 삭제한다', async () => {
  const { service, removed } = setup();
  const result = await service.capture();
  assert.equal(result.status, 'completed');
  assert.deepEqual(result.pages.map(item => item.pageId), ['page-1', 'page-2']);
  assert.deepEqual(result.pages.map(item => item.sourcePageNumber), [1, 2]);
  assert.equal(removed.length, 2);
  assert.ok(result.pages.every(item => item.privacyStatus === 'unredacted'));
});

test('일부 OCR 실패는 성공한 페이지를 잃지 않고 실패 번호를 반환한다', async () => {
  const { service, removed } = setup({ recognize: async uri => {
    if (uri.endsWith('1.jpg')) throw new Error('OCR failed');
    return page('page-2');
  } });
  const result = await service.capture();
  assert.equal(result.status, 'partial');
  assert.deepEqual(result.failedPages, [1]);
  assert.equal(result.pages[0].pageId, 'page-2');
  assert.equal(result.pages[0].sourcePageNumber, 2);
  assert.equal(removed.length, 2);
});

test('모든 페이지의 OCR이 실패해도 임시 파일을 삭제한다', async () => {
  const { service, removed } = setup({ recognize: async () => { throw new Error('failed'); } });
  const result = await service.capture();
  assert.equal(result.status, 'failed');
  assert.deepEqual(result.failedPages, [1, 2]);
  assert.equal(removed.length, 2);
});

test('취소는 OCR을 실행하지 않는다', async () => {
  const { service } = setup({
    scan: async () => ({ status: 'cancel', images: [] }),
    recognize: async () => { assert.fail('OCR 호출'); },
  });
  assert.equal((await service.capture()).status, 'cancelled');
});

test('스캐너 오류 뒤에도 다음 촬영을 시작할 수 있다', async () => {
  let attempts = 0;
  const { service } = setup({ scan: async () => {
    if (attempts++ === 0) throw new Error('camera denied');
    return { status: 'cancel', images: [] };
  } });
  await assert.rejects(service.capture(), /camera denied/);
  assert.equal((await service.capture()).status, 'cancelled');
});

test('빈 스캔 결과를 성공으로 표시하지 않는다', async () => {
  const { service } = setup({ scan: async () => ({ status: 'success', images: [] }) });
  await assert.rejects(service.capture(), /페이지가 없습니다/);
});

test('5장 초과 시 모든 임시 파일을 정리하고 입력을 거절한다', async () => {
  const { service, removed } = setup({
    scan: async () => ({ status: 'success', images: Array.from({ length: 6 }, (_, i) => `file:///scan/${i}.jpg`) }),
    recognize: async () => { assert.fail('OCR 호출'); },
  });
  await assert.rejects(service.capture(), /5장/);
  assert.equal(removed.length, 6);
});

test('임시 파일 삭제 실패를 결과에 포함한다', async () => {
  const { service } = setup({ removeScanFile: async () => { throw new Error('locked'); } });
  const result = await service.capture();
  assert.equal(result.status, 'completed');
  assert.equal(result.cleanupFailures, 2);
});

test('입력 제한 오류와 파일 삭제 오류를 함께 전달한다', async () => {
  const { service } = setup({
    scan: async () => ({ status: 'success', images: Array.from({ length: 6 }, (_, i) => `file:///scan/${i}.jpg`) }),
    removeScanFile: async () => { throw new Error('locked'); },
  });
  await assert.rejects(service.capture(), error => {
    assert.ok(error instanceof CaptureError);
    assert.match(error.message, /5장/);
    assert.equal(error.cleanupFailures, 6);
    return true;
  });
});

test('삭제가 동기적으로 실패해도 잠금을 해제한다', async () => {
  const { service } = setup({ removeScanFile: () => { throw new Error('native unavailable'); } });
  assert.equal((await service.capture()).cleanupFailures, 2);
  assert.equal((await service.capture()).status, 'completed');
});

test('촬영 중 중복 실행을 거절하고 종료 후 다시 촬영할 수 있다', async () => {
  let finish!: () => void;
  const pending = new Promise<void>(resolve => { finish = resolve; });
  const { service } = setup({ scan: async () => {
    await pending;
    return { status: 'cancel', images: [] };
  } });
  const first = service.capture();
  await assert.rejects(service.capture(), /이미/);
  finish();
  await first;
  assert.equal((await service.capture()).status, 'cancelled');
});

test('가상 문서는 네이티브 파일 삭제 대상으로 넘기지 않는다', async () => {
  const { service, released } = setup();
  await service.releasePages([page('real'), { ...page('sample'), origin: 'synthetic' }]);
  assert.deepEqual(released, ['real']);
});

test('입력 이미지 삭제 실패 수를 반환한다', async () => {
  const { service } = setup({ releasePage: async () => { throw new Error('locked'); } });
  assert.equal(await service.releasePages([page('real')]), 1);
});

test('좌표는 이미지 픽셀 범위로 변환하며 글자 영역을 안쪽으로 줄이지 않는다', () => {
  assert.deepEqual(toPixelRect({ x: 0.1, y: 0.2, width: 0.3, height: 0.1 }, 1000, 1000),
    { x: 100, y: 200, width: 300, height: 101 });
  assert.deepEqual(toPixelRect({ x: -0.1, y: 0.9, width: 0.3, height: 0.3 }, 100, 100),
    { x: 0, y: 90, width: 20, height: 10 });
  assert.throws(() => toPixelRect({ x: NaN, y: 0, width: 1, height: 1 }, 100, 100));
});
