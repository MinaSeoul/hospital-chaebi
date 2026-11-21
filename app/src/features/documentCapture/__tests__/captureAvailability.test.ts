import assert from 'node:assert/strict';
import { test } from 'node:test';
import { assessAvailability } from '../captureAvailability';

const android = { canScan: true, cameraPermission: 'notRequired', languages: ['ko-KR'] };

test('안드로이드 스캐너는 앱 카메라 권한 없이 사용할 수 있다', () => {
  const result = assessAvailability('android', true, android);
  assert.equal(result.available, true);
  assert.match(result.message, /다운로드/);
});

test('Google Play 서비스를 사용할 수 없으면 이유를 표시한다', () => {
  const result = assessAvailability('android', true, {
    ...android, canScan: false, unavailableReason: 'Google Play 서비스 업데이트 필요',
  });
  assert.equal(result.available, false);
  assert.equal(result.message, 'Google Play 서비스 업데이트 필요');
});

test('네이티브 모듈이 없는 Expo Go에서는 실제 스캔을 막는다', () => {
  for (const platform of ['ios', 'android']) {
    assert.equal(assessAvailability(platform, false, null).available, false);
    assert.match(assessAvailability(platform, false, null).message, /개발 빌드/);
  }
});

test('iOS 카메라 권한을 거절하면 스캔을 막는다', () => {
  assert.equal(assessAvailability('ios', true, { ...android, cameraPermission: 'denied' }).available, false);
  assert.equal(assessAvailability('ios', true, { ...android, cameraPermission: 'authorized' }).available, true);
});

test('한국어 OCR을 사용할 수 없으면 스캔을 막는다', () => {
  assert.equal(assessAvailability('android', true, { ...android, languages: ['en-US'] }).available, false);
});

test('웹에서는 네이티브 모듈 여부와 관계없이 실제 스캔을 막는다', () => {
  assert.equal(assessAvailability('web', true, android).available, false);
});
