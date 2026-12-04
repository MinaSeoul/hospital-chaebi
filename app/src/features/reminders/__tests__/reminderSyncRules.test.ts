import assert from 'node:assert/strict';
import test from 'node:test';

import type { DraftResult } from '../../calendar/phoneEventDraft';
import { reminderSignature, reminderWanted } from '../reminderSyncRules';

const ok = (needsReview = false): DraftResult => ({
  ok: true, needsReview,
  draft: { title: '위내시경', dateKey: '2026-12-10', startTime: '09:30', endTime: null, location: '가상병원', notes: null },
});

test('확인을 마친 일정만 알림을 만든다', () => {
  assert.equal(reminderWanted(ok(), false, ['1d']), true);
  assert.equal(reminderWanted(ok(true), false, ['1d']), false);
  assert.equal(reminderWanted({ ok: false, reason: '날짜 없음' }, false, ['1d']), false);
});

test('끈 일정이나 알림 시점을 고르지 않은 경우는 만들지 않는다', () => {
  assert.equal(reminderWanted(ok(), true, ['1d']), false);
  assert.equal(reminderWanted(ok(), false, []), false);
});

test('알림 글·시각에 쓰이는 값이나 알림 시점이 바뀌면 표식이 달라진다', () => {
  const base = ok();
  if (!base.ok) throw new Error('unreachable');
  const same = reminderSignature(base.draft, ['1d', '1h']);
  assert.equal(reminderSignature({ ...base.draft, notes: '메모만 다름' }, ['1d', '1h']), same);
  assert.notEqual(reminderSignature({ ...base.draft, startTime: '10:00' }, ['1d', '1h']), same);
  assert.notEqual(reminderSignature({ ...base.draft, dateKey: '2026-12-11' }, ['1d', '1h']), same);
  assert.notEqual(reminderSignature(base.draft, ['1d']), same);
});
