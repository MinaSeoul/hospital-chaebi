import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { ExtractionMeta, VisitPlan } from '../../../types/visitPlan';
import { toPlanView } from '../../plan/viewModel';
import { eventShareDraft, manualShareDraft, shareMessage } from '../scheduleShareMessage';

const REVIEW_MESSAGE = '날짜와 시간을 먼저 확인해 주세요.';

function plan(options: {
  hospital?: string | null;
  location?: string | null;
  date?: string | null;
  times?: { start: string | null; end: string | null }[];
} = {}): VisitPlan {
  const meta: ExtractionMeta = {
    confidence: null, status: 'extracted', evidence_ids: [], needs_review: false, review_reason: null,
  };
  const { hospital = '가상병원', location = '본관 2층', date = '2026-12-04', times = [{ start: '09:30', end: null }] } = options;
  return {
    schema_version: '1.0', document_id: 'share-test',
    document: {
      doc_type: 'exam_appointment', source_type: 'paper_photo', hospital,
      pages: [], completeness: 'complete', group_id: null,
    },
    events: [{
      event_id: 'event-1', kind: 'exam',
      fields: {
        ...(date === null ? {} : { date: { ...meta, value: date } }),
        ...(location === null ? {} : { location: { ...meta, value: location } }),
      },
      times: times.map(time => ({ ...meta, kind: 'appointment' as const, ...time })),
    }],
    instructions: [], contacts: [], evidence: [],
  };
}

function draftOf(value: VisitPlan) {
  const view = toPlanView(value);
  return eventShareDraft(view.events[0], view.hospital);
}

function ready(value: ReturnType<typeof draftOf>) {
  assert.equal(value.status, 'ready');
  if (value.status !== 'ready') throw new Error('unreachable');
  return value;
}

test('the place is optional and the summary is shared by default', () => {
  const draft = ready(draftOf(plan()));
  assert.equal(shareMessage(draft, false), '병원 일정\n2026년 12월 4일 (금)\n오전 9:30');
  assert.doesNotMatch(shareMessage(draft, false), /가상병원|본관/);
  assert.equal(shareMessage(draft, true), '병원 일정\n2026년 12월 4일 (금)\n오전 9:30\n장소 가상병원 본관 2층');
});

test('turning the place option on without a place keeps the summary only', () => {
  const draft = ready(draftOf(plan({ hospital: null, location: null })));
  assert.equal(draft.place, null);
  assert.equal(shareMessage(draft, true), shareMessage(draft, false));
});

test('the hospital name is not repeated when the place already says it', () => {
  const draft = ready(draftOf(plan({ hospital: '가상병원', location: '가상병원' })));
  assert.equal(draft.place, '가상병원');
});

test('a start and end time are shown as a range and a missing time stays unknown', () => {
  const range = ready(draftOf(plan({ times: [{ start: '14:15', end: '15:00' }] })));
  assert.match(shareMessage(range, false), /오후 2:15 ~ 오후 3:00$/);
  const none = ready(draftOf(plan({ times: [] })));
  assert.match(shareMessage(none, false), /시간 미정$/);
});

test('a schedule without a usable date asks for confirmation and shares no details', () => {
  for (const date of [null, '2026-02-30']) {
    const draft = draftOf(plan({ date }));
    assert.deepEqual(draft, { status: 'review', message: REVIEW_MESSAGE });
  }
});

test('a time that needs review blocks sharing', () => {
  const value = plan();
  value.events[0].times[0].needs_review = true;
  assert.deepEqual(draftOf(value), { status: 'review', message: REVIEW_MESSAGE });
});

test('a date that needs review blocks sharing', () => {
  const value = plan();
  value.events[0].fields.date!.needs_review = true;
  assert.deepEqual(draftOf(value), { status: 'review', message: REVIEW_MESSAGE });
});

test('a manual schedule never shares the title or memo', () => {
  const draft = manualShareDraft({
    id: 'manual-1', dateKey: '2026-12-04', time: '09:30',
    title: '비공개 일정 이름', memo: '비공개 메모', place: '본관 2층',
  });
  assert.equal(draft.status, 'ready');
  if (draft.status !== 'ready') return;
  for (const includePlace of [false, true]) {
    const message = shareMessage(draft, includePlace);
    assert.doesNotMatch(message, /비공개/);
    assert.match(message, /오전 9:30/);
  }
  assert.equal(shareMessage(draft, true), '병원 일정\n2026년 12월 4일 (금)\n오전 9:30\n장소 본관 2층');
});

test('a manual place made of blanks is treated as no place', () => {
  const draft = manualShareDraft({
    id: 'manual-2', dateKey: '2026-12-04', time: null, title: '일정', memo: null, place: ' \n\t ',
  });
  assert.equal(draft.status, 'ready');
  if (draft.status !== 'ready') return;
  assert.equal(draft.place, null);
});

test('line breaks and repeated spaces in the place collapse to single spaces', () => {
  const draft = manualShareDraft({
    id: 'manual-3', dateKey: '2026-12-04', time: null, title: '일정', memo: null, place: '본관\n  2층   채혈실',
  });
  assert.equal(draft.status, 'ready');
  if (draft.status !== 'ready') return;
  assert.equal(draft.place, '본관 2층 채혈실');
});

test('a message at the 200 character limit is kept whole and one more is shortened', () => {
  const summary = '병원 일정\n2026년 12월 4일 (금)\n시간 미정';
  const prefix = `${summary}\n장소 `;
  const base = { id: 'manual-4', dateKey: '2026-12-04', time: null, title: '일정', memo: null };

  const exact = manualShareDraft({ ...base, place: 'a'.repeat(200 - prefix.length) });
  assert.equal(exact.status, 'ready');
  if (exact.status !== 'ready') return;
  const whole = shareMessage(exact, true);
  assert.equal(whole.length, 200);
  assert.ok(!whole.endsWith('…'));

  const over = manualShareDraft({ ...base, place: 'a'.repeat(200 - prefix.length + 1) });
  assert.equal(over.status, 'ready');
  if (over.status !== 'ready') return;
  const shortened = shareMessage(over, true);
  assert.equal(shortened.length, 200);
  assert.ok(shortened.endsWith('…'));
  assert.ok(shortened.startsWith(prefix));
});
