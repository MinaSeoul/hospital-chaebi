import assert from 'node:assert/strict';
import { test } from 'node:test';
import { assessAvailability } from '../captureAvailability';
test('iOS and Android scanners do not depend on OCR capability', () => {
  for (const platform of ['ios', 'android']) assert.equal(assessAvailability(platform, true, { canScan: true, cameraPermission: 'notRequired' }).available, true);
});
test('missing native scanner and web are unavailable', () => {
  assert.equal(assessAvailability('ios', false, null).available, false);
  assert.equal(assessAvailability('web', true, { canScan: true, cameraPermission: 'authorized' }).available, false);
});
test('denied camera or unsupported device is unavailable', () => {
  for (const cameraPermission of ['denied', 'restricted']) assert.equal(assessAvailability('ios', true, { canScan: true, cameraPermission }).available, false);
  assert.equal(assessAvailability('android', true, { canScan: false, cameraPermission: 'notRequired' }).available, false);
});
