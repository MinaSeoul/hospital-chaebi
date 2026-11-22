import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createOcrReader } from '../ocrReader';
import { detectPrivacyMasksBatch } from '../piiDetector';

test('native word coordinates reach masking while preserving an appointment date', async () => {
  const read = createOcrReader(() => ({
    getSupportedLanguages: async () => ['ko-KR'],
    recognize: async () => ({ blocks: [{ lines: [
      { text: '환자명 홍길동', boundingBox: { x: 0.1, y: 0.1, width: 0.7, height: 0.04 }, elements: [
        { text: '환자명', boundingBox: { x: 0.1, y: 0.1, width: 0.2, height: 0.04 } },
        { text: '홍길동', boundingBox: { x: 0.4, y: 0.1, width: 0.2, height: 0.04 } },
      ] },
      { text: '예약일 2026-12-01', boundingBox: { x: 0.1, y: 0.4, width: 0.7, height: 0.04 }, elements: [
        { text: '예약일', boundingBox: { x: 0.1, y: 0.4, width: 0.2, height: 0.04 } },
        { text: '2026-12-01', boundingBox: { x: 0.4, y: 0.4, width: 0.3, height: 0.04 } },
      ] },
    ] }] }),
  }));
  const lines = await read('file:///synthetic.jpg', 1000, 2000);
  const [masks] = detectPrivacyMasksBatch([{ lines, width: 1000, height: 2000 }]);
  assert.ok(masks.some(mask => mask.x <= 0.5 && mask.x + mask.width >= 0.5 && mask.y <= 0.12 && mask.y + mask.height >= 0.12));
  assert.ok(!masks.some(mask => mask.y <= 0.42 && mask.y + mask.height >= 0.42));
});
