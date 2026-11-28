import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { ExtractionMeta, VisitPlan } from '../../../types/visitPlan';
import { draftFromEvent } from '../../calendar/phoneEventDraft';
import { planReminders } from '../../reminders/reminderPlan';
import { eventShareDraft, manualShareDraft, shareMessage } from '../../share/scheduleShareMessage';
import { applyDateEdits, editKey } from '../planEdits';
import { toPlanView } from '../viewModel';

function sample(): VisitPlan {
  const meta: ExtractionMeta = {
    confidence: null, status: 'extracted', evidence_ids: ['E1'],
    needs_review: false, review_reason: null,
  };
  return {
    schema_version: '1.0', document_id: 'test-plan',
    document: {
      doc_type: 'exam_appointment', source_type: 'paper_photo', hospital: '가상병원',
      pages: [], completeness: 'complete', group_id: null,
    },
    events: [{
      event_id: 'event-1', kind: 'exam',
      fields: {
        date: { ...meta, value: '2026-11-25' },
        exam_name: { ...meta, value: '검사' },
        location: { ...meta, value: '본관 2층' },
      },
      times: [
        { ...meta, kind: 'arrive_by', start: '09:00', end: null },
        { ...meta, kind: 'appointment', start: '09:30', end: null },
      ],
    }],
    instructions: [{
      ...meta, instruction_id: 'I1', category: 'bring', text: '신분증을 가져오세요.',
      applies_to: ['event-1'], condition: null, timing: null,
    }],
    contacts: [],
    evidence: [{ id: 'E1', page: 1, text: '2026년 11월 25일', bbox: null, source: 'printed' }],
  };
}

function calendarDraft(plan: VisitPlan) {
  const view = toPlanView(plan);
  const result = draftFromEvent(view.events[0], view.hospital, view.contacts);
  assert.ok(result.ok);
  return result;
}

test('calendar and reminders use appointment time while keeping arrival guidance', () => {
  const plan = sample();
  const view = toPlanView(plan);
  const { draft } = calendarDraft(plan);
  assert.equal(draft.startTime, '09:30');
  assert.equal(view.events[0].times.length, 2);
  assert.ok(draft.notes?.includes(plan.instructions[0].text));
  const reminders = planReminders(draft, ['at', '1h'], new Date(2026, 10, 24));
  assert.equal(reminders.planned[0].fireAt.getHours(), 8);
  assert.equal(reminders.planned[0].fireAt.getMinutes(), 30);
});

test('an unresolved date blocks calendar export until the user confirms it', () => {
  const plan = sample();
  plan.events[0].fields.date!.value = null;
  plan.events[0].fields.date!.needs_review = true;
  plan.events[0].fields.date!.review_reason = 'incomplete';
  const view = toPlanView(plan);
  assert.equal(draftFromEvent(view.events[0], view.hospital).ok, false);
  const edited = applyDateEdits(plan, {
    [editKey(plan.document_id, 'event-1')]: { dateKey: '2026-11-26' },
  });
  const { draft, needsReview } = calendarDraft(edited);
  assert.equal(draft.dateKey, '2026-11-26');
  assert.equal(needsReview, false);
  assert.equal(plan.events[0].fields.date!.value, null);
  assert.deepEqual(edited.events[0].fields.date!.evidence_ids, ['E1']);
  assert.deepEqual(edited.evidence, plan.evidence);
});

test('uncertain times remain marked in calendar and reminder guidance', () => {
  const plan = sample();
  plan.events[0].times[1].needs_review = true;
  plan.events[0].times[1].review_reason = 'low_confidence';
  const { draft, needsReview } = calendarDraft(plan);
  assert.equal(needsReview, true);
  const { planned } = planReminders(draft, ['at'], new Date(2026, 10, 24), needsReview);
  assert.match(planned[0].body, /확인 필요/);
});

test('missing times stay unknown and past reminder times are skipped', () => {
  const plan = sample();
  plan.events[0].times = [];
  const { draft } = calendarDraft(plan);
  assert.equal(draft.startTime, null);
  const { planned, skipped } = planReminders(draft, ['1d', '1h', 'at'], new Date(2026, 10, 25, 8, 30));
  assert.deepEqual(skipped, ['1d', '1h']);
  assert.equal(planned.length, 1);
  assert.equal(planned[0].fireAt.getHours(), 9);
  assert.match(planned[0].body, /시간 미정/);
});

test('unlinked preparation remains visible without being attached to another event', () => {
  const plan = sample();
  plan.instructions[0].applies_to = ['unknown-event'];
  const view = toPlanView(plan);
  assert.equal(view.events[0].instructions.length, 0);
  assert.equal(view.unlinkedInstructions[0].text, plan.instructions[0].text);
});

test('KakaoTalk preview uses edited schedule values and limits shared information', () => {
  const original = sample();
  original.events[0].fields.exam_name!.value = '가상검사';
  original.events[0].times[1].needs_review = true;
  const before = toPlanView(original);
  assert.equal(eventShareDraft(before.events[0], before.hospital).status, 'review');

  const edited = applyDateEdits(original, {
    [editKey(original.document_id, 'event-1')]: {
      dateKey: '2026-12-04', times: [{ index: 1, start: '14:15', end: '15:00' }], location: '별관 1층',
    },
  });
  const view = toPlanView(edited);
  const draft = eventShareDraft(view.events[0], view.hospital);
  assert.equal(draft.status, 'ready');
  if (draft.status !== 'ready') return;
  assert.equal(shareMessage(draft, false), '병원 일정\n2026년 12월 4일 (금)\n오후 2:15 ~ 오후 3:00');
  assert.equal(shareMessage(draft, true), '병원 일정\n2026년 12월 4일 (금)\n오후 2:15 ~ 오후 3:00\n장소 가상병원 별관 1층');
});

test('confirming the original date and time unlocks sharing without changing the schedule', () => {
  const plan = sample();
  plan.events[0].fields.date!.needs_review = true;
  plan.events[0].times[1].needs_review = true;
  const before = toPlanView(plan);
  assert.equal(eventShareDraft(before.events[0], before.hospital).status, 'review');

  const view = toPlanView(applyDateEdits(plan, {
    [editKey(plan.document_id, 'event-1')]: {
      dateKey: '2026-11-25', times: [{ index: 1, start: '09:30', end: null }],
    },
  }));
  const draft = eventShareDraft(view.events[0], view.hospital);
  assert.equal(draft.status, 'ready');
  if (draft.status !== 'ready') return;
  assert.equal(shareMessage(draft, false), '병원 일정\n2026년 11월 25일 (수)\n오전 9:30');
});

test('KakaoTalk preview preserves unknown times and truncates only the optional place', () => {
  const schedule = { id: 'example', dateKey: '2026-12-04', time: null, title: '환자 이름', memo: '비공개 메모', place: '🏥'.repeat(110) };
  assert.equal(manualShareDraft({ ...schedule, dateKey: '2026-02-30' }).status, 'review');
  const draft = manualShareDraft(schedule);
  assert.equal(draft.status, 'ready');
  if (draft.status !== 'ready') return;
  const summary = '병원 일정\n2026년 12월 4일 (금)\n시간 미정';
  assert.equal(shareMessage(draft, false), summary);
  const withPlace = shareMessage(draft, true);
  assert.ok(withPlace.length <= 200);
  assert.match(withPlace, /^병원 일정\n2026년 12월 4일 \(금\)\n시간 미정\n장소 (?:🏥)+…$/u);
});

test('a saved display name replaces the generic title without changing the extracted event', () => {
  const plan = sample();
  const source = plan.events[0];
  source.kind = 'unknown';
  delete source.fields.exam_name;
  const key = editKey(plan.document_id, source.event_id);
  const edits = JSON.parse(JSON.stringify({ [key]: { title: 'MRI 검사' } }));
  assert.equal(toPlanView(plan, edits).events[0].title, 'MRI 검사');
  assert.equal(toPlanView(plan).events[0].title, '일정');
  assert.equal(source.fields.exam_name, undefined);
});
