import assert from 'node:assert/strict';
import { test } from 'node:test';
import { candidateSourceLabel, documentOfPage } from '../candidateSource';
import { evidenceLines } from '../evidenceLines';
import type { EvidenceView } from '../viewModel';

const pages = [
  { number: 1, masked_image_id: 'docA_p01' },
  { number: 2, masked_image_id: 'docB_p01' },
  { number: 3, masked_image_id: 'docB_p02' },
];

test('candidates from merged documents say which document they came from', () => {
  const docOf = documentOfPage(pages);
  assert.equal(candidateSourceLabel(null, [1], docOf), '안내문 1에서 읽음');
  assert.equal(candidateSourceLabel(null, [3], docOf), '안내문 2에서 읽음');
  assert.equal(candidateSourceLabel('손글씨', [2], docOf), '안내문 2에서 읽음 · 손글씨');
  assert.equal(candidateSourceLabel(null, [1, 2], docOf), '');
});

test('a single document shows only the mark', () => {
  const docOf = documentOfPage([pages[0]]);
  assert.equal(candidateSourceLabel('손글씨', [1], docOf), '손글씨');
  assert.equal(candidateSourceLabel(null, [1], docOf), '');
});

const ev = (id: string, text: string, page = 1, bbox: EvidenceView['bbox'] = null): EvidenceView =>
  ({ id, text, page, bbox, sourceLabel: null });

test('a short piece split from a table cell is joined to the line above', () => {
  const lines = evidenceLines([
    ev('a', '대한외래 B2 채혈', 1, [0.1, 0.50, 0.3, 0.52]),
    ev('b', '실', 1, [0.18, 0.52, 0.22, 0.54]),
    ev('c', '암병원 1층 채혈실', 2, [0.1, 0.5, 0.3, 0.52]),
  ]);
  assert.deepEqual(lines.map((l) => l.text), ['대한외래 B2 채혈실', '암병원 1층 채혈실']);
});

test('pieces far apart or on another page are not joined', () => {
  assert.deepEqual(evidenceLines([ev('a', '유방센터외', 1, [0.1, 0.1, 0.3, 0.12]), ev('b', '과', 1, [0.1, 0.8, 0.2, 0.82])]).map((l) => l.text), ['유방센터외', '과']);
  assert.deepEqual(evidenceLines([ev('a', '유방센터외', 1), ev('b', '과', 2)]).map((l) => l.text), ['유방센터외', '과']);
});

test('the same text read from two documents is shown once', () => {
  assert.deepEqual(evidenceLines([ev('a', '2027-03-02 (화)', 1), ev('b', '2027-03-02  (화)', 2)]).map((l) => l.text), ['2027-03-02 (화)']);
});

test('a line left with an open bracket is joined to the next piece', () => {
  assert.deepEqual(evidenceLines([
    ev('a', 'CBC (Differential count 제외, 24H', 1, [0.1, 0.40, 0.5, 0.42]),
    ev('b', '가능)', 1, [0.1, 0.42, 0.2, 0.44]),
  ]).map((l) => l.text), ['CBC (Differential count 제외, 24H 가능)']);
  assert.deepEqual(evidenceLines([ev('a', '유방센터외', 1), ev('b', '과)', 1)]).map((l) => l.text), ['유방센터외과)']);
});
