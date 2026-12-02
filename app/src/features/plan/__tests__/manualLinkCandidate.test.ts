import assert from 'node:assert/strict';
import test from 'node:test';
import { manualCandidate, validLink } from '../preparationLinks';
import { normalizeManual, replaceManual, type ManualSchedule } from '../../schedule/manualSchedule';
import { draftFromManual } from '../../calendar/phoneEventDraft';
import { manualShareDraft } from '../../share/scheduleShareMessage';

const legacy: ManualSchedule = { id: 'm1', title: 'MRI', dateKey: '2026-12-10', time: '10:00',
  place: '검증병원 2층', memo: null };

test('legacy locations stay intact and do not become an inferred hospital', () => {
  assert.equal(manualCandidate(legacy).hospital, null);
  assert.equal(normalizeManual(legacy).place, legacy.place);
});

test('hospital metadata is normalized and invalidates an old automatic match when edited', () => {
  const saved = replaceManual([legacy], legacy.id, { ...legacy, hospital: ' 검증병원 ', place: ' 2층 ' })[0];
  const before = manualCandidate(saved);
  assert.equal(before.hospital, '검증병원');
  const link = { mode: 'automatic' as const, targets: [{ key: before.key, revision: before.revision }] };
  assert.equal(validLink(link, [before]), true);
  assert.equal(validLink(link, [manualCandidate({ ...saved, hospital: '다른병원' })]), false);
  assert.equal(validLink(link, [manualCandidate({ ...saved, dateKey: '2026-12-11' })]), false);
  const calendar = draftFromManual(saved);
  assert.ok(calendar.ok);
  assert.equal(calendar.draft.location, '검증병원 2층');
  const shared = manualShareDraft(saved);
  assert.equal(shared.status, 'ready');
  assert.ok(shared.status === 'ready');
  assert.equal(shared.place, '검증병원 2층');
});

test('new manual schedules reject invalid calendar values', () => {
  assert.throws(() => normalizeManual({ ...legacy, dateKey: '2026-02-30' }));
  assert.throws(() => normalizeManual({ ...legacy, time: '25:00' }));
});
