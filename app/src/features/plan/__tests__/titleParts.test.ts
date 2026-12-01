import assert from 'node:assert/strict';
import { test } from 'node:test';
import { splitTitle } from '../titleParts';

test('long notes in brackets and trailing parentheses move under the name', () => {
  assert.deepEqual(splitTitle('CBC (Differential count 제외, 24H 가능)'), { main: 'CBC', extra: 'Differential count 제외, 24H 가능' });
  assert.deepEqual(splitTitle('Liver Panel 2(γ-GT제외)(검사24시간가능)'), { main: 'Liver Panel 2', extra: 'γ-GT제외 · 검사24시간가능' });
  assert.deepEqual(splitTitle('[급여기준외 S코드]AMH(Anti-Mullerian hormone)'), { main: 'AMH', extra: '급여기준외 S코드 · Anti-Mullerian hormone' });
  assert.deepEqual(splitTitle('CT Chest Low Dose + 3D (noncontrast)'), { main: 'CT Chest Low Dose + 3D', extra: 'noncontrast' });
});

test('short Korean qualifiers stay in the name', () => {
  assert.deepEqual(splitTitle('CT(흉부)'), { main: 'CT(흉부)', extra: null });
  assert.deepEqual(splitTitle('위내시경(수면)'), { main: '위내시경(수면)', extra: null });
  assert.deepEqual(splitTitle('Brain MRI (비조영)'), { main: 'Brain MRI (비조영)', extra: null });
});

test('names without notes or with parentheses in the middle are unchanged', () => {
  assert.deepEqual(splitTitle('Mammography Routine'), { main: 'Mammography Routine', extra: null });
  assert.deepEqual(splitTitle('SONO Breast Axilla Doppler (Post op) (1) - Detailed'), { main: 'SONO Breast Axilla Doppler (Post op) (1) - Detailed', extra: null });
  assert.deepEqual(splitTitle('(조영제 사용)'), { main: '(조영제 사용)', extra: null });
});
