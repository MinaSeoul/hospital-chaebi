import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { ExtractionMeta, VisitPlan } from '../../../types/visitPlan';
import { draftFromEvent, draftFromManual } from '../../calendar/phoneEventDraft';
import { planReminders } from '../../reminders/reminderPlan';
import { replaceNotificationIds } from '../../reminders/reminderReplacement';
import { replaceManual, type ManualSchedule } from '../../schedule/manualSchedule';
import { applyDateEdits, editKey, mergeEventEdit, validateEventEdit } from '../planEdits';
import { toPlanView } from '../viewModel';

const manual: ManualSchedule = {
  id: 'manual-1', title: '진료', dateKey: '2026-11-28', time: '09:07', place: '본관', memo: '메모',
};

function sample(): VisitPlan {
  const meta: ExtractionMeta = {
    confidence: 0.6, status: 'extracted', evidence_ids: ['E1'],
    needs_review: true, review_reason: 'low_confidence',
  };
  return {
    schema_version: '1.0', document_id: 'edit-test',
    document: { doc_type: 'exam_appointment', source_type: 'paper_photo', hospital: '가상병원',
      pages: [], completeness: 'complete', group_id: null },
    events: [{
      event_id: 'event-1', kind: 'exam',
      fields: {
        date: { ...meta, value: '2026-11-28' },
        exam_name: { ...meta, value: '검사' },
        location: { ...meta, value: '본관' },
      },
      times: [
        { ...meta, kind: 'arrive_by', start: '09:00', end: null },
        { ...meta, kind: 'appointment', start: '09:30', end: '10:00' },
      ],
    }],
    instructions: [{ ...meta, instruction_id: 'I1', category: 'bring', text: '신분증을 가져오세요.',
      applies_to: ['event-1'], condition: null, timing: null }],
    contacts: [],
    evidence: [{ id: 'E1', page: 1, text: '11월 28일 본관 9시 30분', bbox: null, source: 'printed' }],
  };
}

const key = editKey('edit-test', 'event-1');

test('manual edits retain identity and other schedules without mutating input', () => {
  const other = { ...manual, id: 'manual-2' };
  const result = replaceManual([manual, other], manual.id, {
    ...manual, title: '  수정 진료  ', dateKey: '2026-12-01', time: '10:17', place: ' 별관 ', memo: '',
  });
  assert.equal(result.length, 2);
  assert.deepEqual(result[0], { ...manual, title: '수정 진료', dateKey: '2026-12-01', time: '10:17', place: '별관', memo: null });
  assert.equal(result[1], other);
  assert.equal(manual.time, '09:07');
  const draft = draftFromManual(result[0]);
  assert.ok(draft.ok);
  const { planned } = planReminders(draft.draft, ['at'], new Date(2026, 10, 23));
  assert.equal(planned[0].fireAt.getDate(), 1);
  assert.equal(planned[0].fireAt.getMonth(), 11);
  assert.equal(planned[0].fireAt.getMinutes(), 17);
  assert.match(planned[0].body, /별관/);
});

test('missing manual schedules and invalid input cannot replace an entry', () => {
  assert.throws(() => replaceManual([manual], 'missing', manual));
  assert.throws(() => replaceManual([manual], manual.id, { ...manual, title: ' ' }));
  for (const dateKey of ['2026-02-29', '2026-11-31', '2026-13-01']) {
    assert.throws(() => replaceManual([manual], manual.id, { ...manual, dateKey }));
  }
  assert.throws(() => replaceManual([manual], manual.id, { ...manual, time: '24:00' }));
  assert.equal(replaceManual([manual], manual.id, { ...manual, dateKey: '2028-02-29', time: null })[0].time, null);
});

test('document edits preserve raw data, evidence and checklist identities', () => {
  const original = sample();
  const snapshot = JSON.stringify(original);
  const edited = applyDateEdits(original, { [key]: {
    dateKey: '2026-12-01', location: '별관 3층', times: [{ index: 1, start: '10:17', end: '10:40' }],
  } });
  assert.equal(JSON.stringify(original), snapshot);
  assert.equal(edited.document_id, original.document_id);
  assert.equal(edited.events[0].event_id, 'event-1');
  assert.equal(edited.instructions, original.instructions);
  assert.equal(edited.evidence, original.evidence);
  assert.equal(edited.events[0].times[0], original.events[0].times[0]);
  assert.equal(edited.events[0].fields.exam_name, original.events[0].fields.exam_name);
  assert.equal(edited.events[0].fields.location?.value, '별관 3층');
  assert.equal(edited.events[0].fields.location?.status, 'user_confirmed');
  assert.deepEqual(edited.events[0].fields.location?.evidence_ids, ['E1']);
  const view = toPlanView(edited);
  const result = draftFromEvent(view.events[0], view.hospital);
  assert.ok(result.ok);
  assert.equal(result.draft.startTime, '10:17');
  assert.equal(result.draft.dateKey, '2026-12-01');
  assert.equal(result.needsReview, true); // Unchanged arrival time still needs review.
  assert.match(result.draft.notes!, /신분증/);
});

test('editing only the place preserves date and time uncertainty', () => {
  const original = sample();
  const edited = applyDateEdits(original, { [key]: { location: null } });
  assert.equal(edited.events[0].fields.location?.value, null);
  assert.equal(edited.events[0].fields.date, original.events[0].fields.date);
  assert.equal(edited.events[0].times[1], original.events[0].times[1]);
});

test('successive edits merge independently and survive JSON storage', () => {
  const first = mergeEventEdit({ dateKey: '2026-12-01' }, {
    location: '별관', times: [{ index: 1, start: '10:00', end: null }],
  });
  const next = mergeEventEdit(first, { times: [{ index: 0, start: '09:45', end: null }] });
  const restored = JSON.parse(JSON.stringify({ [key]: next }));
  validateEventEdit(restored[key], sample().events[0]);
  const event = applyDateEdits(sample(), restored).events[0];
  assert.equal(event.fields.date?.value, '2026-12-01');
  assert.equal(event.fields.location?.value, '별관');
  assert.deepEqual(event.times.map(t => [t.kind, t.start]), [['arrive_by', '09:45'], ['appointment', '10:00']]);
  const legacy = applyDateEdits(sample(), { [key]: { dateKey: '2026-12-02' } });
  assert.equal(legacy.events[0].times[1].start, '09:30');
});

test('missing times can be entered without fabricating a date', () => {
  const plan = sample();
  plan.events[0].times = [];
  plan.events[0].fields.date!.value = null;
  const patch = { times: [{ index: 0, start: '11:12', end: null }] };
  validateEventEdit(patch, plan.events[0]);
  const event = applyDateEdits(plan, { [key]: patch }).events[0];
  assert.equal(event.fields.date?.value, null);
  assert.equal(event.times[0].start, '11:12');
  assert.equal(event.times[0].status, 'user_confirmed');
  assert.deepEqual(event.times[0].evidence_ids, []);
});

test('invalid dates, times, duplicate slots and reversed intervals are rejected', () => {
  const event = sample().events[0];
  assert.throws(() => validateEventEdit({ dateKey: '2026-02-29' }, event));
  for (const time of [
    { index: 2, start: '09:00', end: null },
    { index: 0, start: '09:60', end: null },
    { index: 0, start: '10:00', end: '09:00' },
    { index: 0, start: null, end: '10:00' },
  ]) assert.throws(() => validateEventEdit({ times: [time] }, event));
  const slot = { index: 0, start: '09:00', end: null };
  assert.throws(() => validateEventEdit({ times: [slot, slot] }, event));
});

function planned() {
  const result = draftFromManual(manual);
  assert.ok(result.ok);
  return planReminders(result.draft, ['at', '1h'], new Date(2026, 10, 23)).planned;
}

test('old alarms are canceled before replacements are scheduled', async () => {
  const calls: string[] = [];
  const ids = await replaceNotificationIds(['old-1', 'old-2'], planned(),
    async id => { calls.push(`cancel:${id}`); },
    async reminder => { calls.push(`schedule:${reminder.offsetId}`); return reminder.offsetId; },
    () => { calls.push('cleared'); });
  assert.deepEqual(calls, ['cancel:old-1', 'cancel:old-2', 'cleared', 'schedule:1h', 'schedule:at']);
  assert.deepEqual(ids, ['1h', 'at']);
});

test('partial scheduling failure cleans up newly created alarms', async () => {
  const canceled: string[] = [];
  let count = 0;
  await assert.rejects(replaceNotificationIds(['old'], planned(),
    async id => { canceled.push(id); },
    async () => { if (count++) throw new Error('schedule failed'); return 'new'; }, () => undefined));
  assert.deepEqual(canceled, ['old', 'new']);
});

test('a cancellation failure keeps stored alarm IDs and prevents new alarms', async () => {
  let cleared = false;
  let scheduled = false;
  await assert.rejects(replaceNotificationIds(['old'], planned(),
    async () => { throw new Error('cancel failed'); },
    async () => { scheduled = true; return 'new'; }, () => { cleared = true; }));
  assert.equal(cleared, false);
  assert.equal(scheduled, false);
});
