import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { ExtractionMeta, VisitPlan } from '../../../types/visitPlan';
import { draftFromEvent } from '../../calendar/phoneEventDraft';
import { planReminders } from '../../reminders/reminderPlan';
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
