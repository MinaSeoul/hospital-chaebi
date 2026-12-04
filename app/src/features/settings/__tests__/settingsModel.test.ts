import assert from 'node:assert/strict';
import test from 'node:test';

import { DEFAULT_SETTINGS, describeOffsets, parseSettings, sortOffsets, toggleOffset } from '../settingsModel';

test('저장된 값이 없거나 깨져 있으면 기본값을 쓴다', () => {
  assert.deepEqual(parseSettings(null), DEFAULT_SETTINGS);
  assert.deepEqual(parseSettings('{깨진'), DEFAULT_SETTINGS);
  assert.deepEqual(parseSettings('[1,2]'), DEFAULT_SETTINGS);
});

test('알 수 없는 값은 버리고 알 수 있는 값만 남긴다', () => {
  const settings = parseSettings(JSON.stringify({ speed: 'fast', voice: 'robot', reminderOffsets: ['1h', 'x', '1h', '1d'] }));
  assert.equal(settings.speed, 'fast');
  assert.equal(settings.voice, 'female');
  assert.deepEqual(settings.reminderOffsets, ['1d', '1h']);
});

test('알림 시점을 모두 끄고 저장한 값은 그대로 비어 있다', () => {
  assert.deepEqual(parseSettings(JSON.stringify({ reminderOffsets: [] })).reminderOffsets, []);
});

test('알림 시점은 항상 먼 시점부터 같은 순서로 두고, 켜고 끌 수 있다', () => {
  assert.deepEqual(sortOffsets(['at', '1d', '1h']), ['1d', '1h', 'at']);
  assert.deepEqual(toggleOffset(['1d'], 'at'), ['1d', 'at']);
  assert.deepEqual(toggleOffset(['1d', 'at'], '1d'), ['at']);
});

test('알림 시점을 읽기 쉬운 글로 만든다', () => {
  assert.equal(describeOffsets(['1h', '1d']), '하루 전, 1시간 전');
  assert.equal(describeOffsets([]), '정해 두지 않았어요');
});
