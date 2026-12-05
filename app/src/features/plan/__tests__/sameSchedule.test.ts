import assert from 'node:assert/strict';
import test from 'node:test';
import { sameScheduleCandidate, similarNames, type NewSchedule, type SavedSchedule } from '../../schedule/sameSchedule';

const saved = (key: string, over: Partial<SavedSchedule> = {}): SavedSchedule => ({
  key, planId: 'old', title: '갑상선 절제술', kindLabel: '수술', dateKey: '2026-12-04', timeText: '오전 11:00',
  hospital: '세브란스병원', ...over,
});
const found = (over: Partial<NewSchedule> = {}): NewSchedule => ({
  title: '갑상선 수술', kind: '수술', dateKey: null, timeText: null, hospital: '세브란스병원', ...over,
});

test('names share a key word even when not identical', () => {
  assert.equal(similarNames('갑상선 수술', '갑상선 절제술'), true);
  assert.equal(similarNames('백내장 수술', '갑상선 절제술'), false);
  // ‘수술’처럼 종류만 같은 이름은 같은 일정으로 보지 않는다.
  assert.equal(similarNames('수술', '갑상선 수술'), false);
});

test('a surgery without a date is asked about the saved surgery', () => {
  assert.equal(sameScheduleCandidate(found(), [saved('a')], 'new')?.key, 'a');
});

test('the same day and time with a slightly different name is asked', () => {
  const event = found({ dateKey: '2026-12-04', timeText: '오전 11:00' });
  assert.equal(sameScheduleCandidate(event, [saved('a')], 'new')?.key, 'a');
});

test('different kind, date, time, hospital or name is not asked', () => {
  const list = [
    saved('exam', { title: '갑상선 초음파', kindLabel: '검사' }),
    saved('day', { dateKey: '2026-12-10' }),
    saved('time', { timeText: '오후 2:00' }),
    saved('hosp', { hospital: '서울대병원' }),
    saved('name', { title: '백내장 수술' }),
    saved('mine', { planId: 'new' }),
  ];
  assert.equal(sameScheduleCandidate(found({ dateKey: '2026-12-04', timeText: '오전 11:00' }), list, 'new'), null);
});

test('the best match comes first', () => {
  const list = [saved('later', { dateKey: '2026-12-20', timeText: null }), saved('exact')];
  assert.equal(sameScheduleCandidate(found({ dateKey: null }), list, 'new')?.key, 'exact');
  assert.equal(sameScheduleCandidate(found({ dateKey: '2026-12-04' }), list, 'new')?.key, 'exact');
});
