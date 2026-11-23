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

type Word = { text: string; frame: { x: number; y: number; w: number; h: number } };
function row(y: number, ...texts: string[]) {
  let x = 50;
  const elements: Word[] = texts.map(text => {
    const w = [...text].length * 24;
    const el = { text, frame: { x, y, w, h: 30 } };
    x += w + 12;
    return el;
  });
  return { text: texts.join(' '), frame: { x: 50, y, w: x - 12 - 50, h: 30 }, elements };
}
const PAGE = { width: 1000, height: 1400 };
function masksOf(lines: ReturnType<typeof row>[]) {
  return detectPrivacyMasksBatch([{ lines, ...PAGE }])[0];
}

function covers(masks: ReturnType<typeof masksOf>, word: Word) {
  const cx = (word.frame.x + word.frame.w / 2) / PAGE.width;
  const cy = (word.frame.y + word.frame.h / 2) / PAGE.height;
  return masks.some(m => m.x <= cx && m.x + m.width >= cx && m.y <= cy && m.y + m.height >= cy);
}

test('patient address with a home phone on the next line is masked', () => {
  const address = row(100, '주소:', '서울시', '종로구', '율곡로', '12');
  const masks = masksOf([address, row(140, '전화:', '02-123-4567')]);
  assert.ok(covers(masks, address.elements[1]));
});

test('patient address and home phone on the same line are masked', () => {
  const address = row(100, '주소:', '서울시', '종로구', '율곡로', '12', '전화:', '02-123-4567');
  const masks = masksOf([address]);
  assert.ok(covers(masks, address.elements[1]));
});

test('hospital address with a main number on the next line stays visible', () => {
  const address = row(1200, '주소:', '서울특별시', '종로구', '대학로', '101');
  const masks = masksOf([address, row(1240, '대표번호', '1588-5700')]);
  assert.ok(!covers(masks, address.elements[1]));
});

test('patient address next to a hospital registration number label is masked', () => {
  const address = row(140, '주소:', '서울시', '종로구', '율곡로', '12');
  const masks = masksOf([row(100, '병원등록번호', '12345678'), address]);
  assert.ok(covers(masks, address.elements[1]));
});

test('hospital address below a hospital directions line stays visible', () => {
  const address = row(1240, '주소:', '서울시', '강남구', '일원로', '81');
  const masks = masksOf([row(1200, '삼성서울병원', '오시는', '길'), address]);
  assert.ok(!covers(masks, address.elements[1]));
});

for (const words of [
  ['자택전화:', '02-123-4567'],
  ['집전화:', '031-123-4567'],
  ['자택전화번호:', '02-123-4567'],
  ['집전화번호:', '02-123-4567'],
  ['자택', '전화번호:', '02-123-4567'],
]) {
  test(`home phone after '${words.slice(0, -1).join(' ')}' is masked`, () => {
    const phone = row(100, ...words);
    assert.ok(covers(masksOf([phone]), phone.elements[phone.elements.length - 1]));
  });
}

test('hospital phone number label stays visible', () => {
  const phone = row(1200, '전화번호:', '02-3410-2114');
  assert.ok(!covers(masksOf([phone]), phone.elements[1]));
});
