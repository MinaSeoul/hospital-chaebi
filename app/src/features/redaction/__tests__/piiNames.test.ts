import assert from 'node:assert/strict';
import { test } from 'node:test';
import { detectPrivacyMasksBatch } from '../piiDetector';
import type { NormalizedRect, OCRLine } from '../types';

function line(y: number, words: [string, number, number][]): OCRLine {
  const elements = words.map(([text, x, w]) => ({ text, frame: { x, y, w, h: 30 } }));
  const left = Math.min(...elements.map(e => e.frame.x));
  const right = Math.max(...elements.map(e => e.frame.x + e.frame.w));
  return { text: words.map(w => w[0]).join(' '), frame: { x: left, y, w: right - left, h: 30 }, elements };
}

function masks(lines: OCRLine[]): NormalizedRect[] {
  return detectPrivacyMasksBatch([{ lines, width: 1000, height: 1500 }])[0];
}

function covers(result: NormalizedRect[], x: number, y: number): boolean {
  return result.some(m => m.x <= x / 1000 && m.x + m.width >= x / 1000 && m.y <= y / 1500 && m.y + m.height >= y / 1500);
}

const registration = () => line(100, [['동록번호', 100, 80], [':12345678', 210, 130]]);
const birth = () => line(340, [['생년월일', 100, 80], [':1950-01-01', 210, 150]]);
const ambiguousName = () => line(260, [['설', 100, 40], ['홍길동', 210, 90]]);

test('table borders attached to names are ignored in same-line and separate-cell fields', () => {
  for (const border of ['|', '│', '┃']) {
    const sameLine = masks([line(100, [['성명', 100, 60], [`${border}홍길동${border}`, 210, 120]])]);
    assert.ok(covers(sameLine, 260, 115));
    const separateCell = masks([
      line(100, [['성명', 100, 60]]), line(100, [[`${border}홍길동`, 210, 110]]),
    ]);
    assert.ok(covers(separateCell, 260, 115));
  }
});

test('border correction stays within explicit name fields', () => {
  const result = masks([
    line(100, [['성명', 100, 60], ['|홍길동', 210, 100]]),
    line(800, [['홍길동', 210, 90]]),
  ]);
  assert.ok(covers(result, 250, 115));
  assert.ok(!covers(result, 250, 815));
  const reverse = masks([
    line(100, [['|홍길동', 210, 100]]),
    line(800, [['성명', 100, 60], ['홍길동', 210, 90]]),
  ]);
  assert.ok(!covers(reverse, 250, 115));
  assert.ok(covers(reverse, 250, 815));
});

test('table borders do not turn appointment fields or staff names into patient names', () => {
  const result = masks([
    line(100, [['성명', 100, 60], ['|홍길동', 210, 100]]),
    line(200, [['의사명', 100, 80], ['|김철수', 210, 100]]),
    line(300, [['예약일', 100, 80], ['|2026-12-01', 210, 160]]),
    line(400, [['|영상진단료', 100, 150]]),
  ]);
  for (const y of [215, 315, 415]) assert.ok(!covers(result, 250, y));
});

test('patient header context alone does not turn a damaged label into a name', () => {
  const result = masks([registration(), ambiguousName(), birth(),
    line(500, [['의사영:김철수', 100, 190], ['[신환]', 320, 80]]),
    line(600, [['예약시간:', 100, 100], ['오전9시', 230, 100]]),
  ]);
  assert.ok(!covers(result, 250, 275));
  assert.ok(!covers(result, 250, 515));
  assert.ok(!covers(result, 250, 615));
});

test('damaged labels remain unresolved with missing patient fields', () => {
  for (const lines of [[ambiguousName()], [registration(), ambiguousName()], [ambiguousName(), birth()],
    [line(100, [['12345678', 210, 130]]), ambiguousName(), birth()],
  ]) assert.ok(!covers(masks(lines), 250, 275));
});

test('ambiguous names remain unresolved across columns and distant fields', () => {
  const farColumn = line(340, [['생년월일', 600, 80], ['1950-01-01', 710, 150]]);
  const distantBirth = line(900, [['생년월일', 100, 80], ['1950-01-01', 210, 150]]);
  const otherCandidate = line(210, [['설', 100, 40], ['김가영', 210, 90]]);
  for (const last of [farColumn, distantBirth]) {
    assert.ok(!covers(masks([registration(), ambiguousName(), last]), 250, 275));
  }
  assert.ok(!covers(masks([registration(), ambiguousName(), otherCandidate, birth()]), 250, 275));
});

test('damaged labels do not spread guessed names to other pages', () => {
  const result = detectPrivacyMasksBatch([
    { lines: [registration(), ambiguousName(), birth()], width: 1000, height: 1500 },
    { lines: [line(100, [['홍길동', 210, 90]])], width: 1000, height: 1500 },
  ]);
  assert.ok(!covers(result[0], 250, 275));
  assert.ok(!covers(result[1], 250, 115));
});

test('instructional text and staff labels remain visible inside a patient header', () => {
  for (const middle of [line(260, [['설', 100, 40], ['진료실', 210, 90]]),
    line(260, [['설', 100, 40], ['휴진', 210, 90]]),
    line(260, [['설', 100, 40], ['연휴안내', 210, 120]]),
    line(260, [['설', 100, 40], ['홍길동교수', 210, 150]]),
    line(260, [['의사영', 100, 80], ['김철수', 210, 90]]),
    line(260, [['설', 100, 40], ['예약', 210, 60], ['변경', 290, 60]]),
  ]) assert.ok(!covers(masks([registration(), middle, birth()]), 250, 275));
});

test('border correction does not mask a doctor with the same name as a patient', () => {
  const result = masks([
    line(100, [['성명', 100, 60], ['홍길동', 210, 90]]),
    line(300, [['의사명', 100, 80], ['|홍길동', 210, 100]]),
  ]);
  assert.ok(covers(result, 250, 115));
  assert.ok(!covers(result, 250, 315));
});

test('an empty name field does not consume a bordered heading in the next cell', () => {
  for (const text of ['|진료과', '│예약일', '┃의사명', '|진료과내과', '|의사명김철수']) {
    const sameLine = masks([line(100, [['성명', 100, 60], [text, 210, 150], ['내과', 400, 80]])]);
    assert.ok(!covers(sameLine, 250, 115));
    assert.ok(!covers(sameLine, 430, 115));
    const separateCell = masks([line(100, [['성명', 100, 60]]), line(100, [[text, 210, 150]])]);
    assert.ok(!covers(separateCell, 250, 115));
  }
});
