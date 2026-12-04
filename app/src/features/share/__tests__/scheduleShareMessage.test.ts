import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { ExtractionMeta, Instruction, InstructionCategory, VisitPlan } from '../../../types/visitPlan';
import { toPlanView, type InstructionView } from '../../plan/viewModel';
import { eventShareDraft, manualShareDraft, shareMessage } from '../scheduleShareMessage';

const REVIEW_MESSAGE = '날짜와 시간을 먼저 확인해 주세요.';
const HEADER = '[병원채비] 병원 일정을 알려 드려요';
const FOOTER = '정확한 내용은 안내문을 확인해 주세요.';

const meta: ExtractionMeta = {
  confidence: null, status: 'extracted', evidence_ids: [], needs_review: false, review_reason: null,
};

function instruction(
  id: string, category: InstructionCategory, text: string, extra: Partial<Instruction> = {},
): Instruction {
  return { ...meta, instruction_id: id, category, text, applies_to: ['event-1'], condition: null, timing: null, ...extra };
}

function plan(options: {
  hospital?: string | null;
  location?: string | null;
  date?: string | null;
  examName?: string | null;
  times?: { start: string | null; end: string | null }[];
  instructions?: Instruction[];
} = {}): VisitPlan {
  const {
    hospital = '가상병원', location = '본관 2층', date = '2026-12-04', examName = '위내시경 검사',
    times = [{ start: '09:30', end: null }], instructions = [],
  } = options;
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
        ...(examName === null ? {} : { exam_name: { ...meta, value: examName } }),
      },
      times: times.map(time => ({ ...meta, kind: 'appointment' as const, ...time })),
    }],
    instructions, contacts: [], evidence: [],
  };
}

function draftOf(value: VisitPlan, linked: InstructionView[] = []) {
  const view = toPlanView(value);
  return eventShareDraft(view.events[0], view.hospital, linked);
}

function ready(value: ReturnType<typeof draftOf>) {
  assert.equal(value.status, 'ready');
  if (value.status !== 'ready') throw new Error('unreachable');
  return value;
}

function manual(extra: Partial<Parameters<typeof manualShareDraft>[0]> = {}) {
  return manualShareDraft({
    id: 'manual-1', dateKey: '2026-12-04', time: '09:30', title: '정형외과 진료', memo: null, place: null, ...extra,
  });
}

test('the message has a header, the schedule with emoji, and a footer; the place is optional', () => {
  const draft = ready(draftOf(plan()));
  assert.equal(shareMessage(draft, false), [
    HEADER,
    '🩺 위내시경 검사\n📅 2026년 12월 4일 (금)\n⏰ 오전 9:30',
    FOOTER,
  ].join('\n\n'));
  assert.doesNotMatch(shareMessage(draft, false), /가상병원|본관/);
  assert.match(shareMessage(draft, true), /⏰ 오전 9:30\n📍 가상병원 본관 2층\n\n/);
});

test('an edited or generated event title is shared as the title line', () => {
  const view = toPlanView(plan({ examName: null }));
  const draft = ready(eventShareDraft(view.events[0], view.hospital));
  assert.equal(draft.title, view.events[0].title);
  assert.match(shareMessage(draft, false), new RegExp(`^🩺 ${view.events[0].title}$`, 'm'));
});

test('preparation is listed with important items first and conditions in brackets', () => {
  const draft = ready(draftOf(plan({
    instructions: [
      instruction('I1', 'bring', '신분증 지참'),
      instruction('I2', 'fasting', '검사 전날 밤 9시부터 금식'),
      instruction('I3', 'medication', '아스피린은 검사 5일 전부터 중단', { condition: '아스피린을 먹는 경우' }),
      instruction('I4', 'companion', '보호자 동행'),
    ],
  })));
  assert.equal(shareMessage(draft, false), [
    HEADER,
    '🩺 위내시경 검사\n📅 2026년 12월 4일 (금)\n⏰ 오전 9:30',
    '❗ 검사 전날 밤 9시부터 금식\n❗ 아스피린은 검사 5일 전부터 중단 (아스피린을 먹는 경우)\n• 신분증 지참\n• 보호자 동행',
    FOOTER,
  ].join('\n\n'));
});

test('preparation that needs review is left out', () => {
  const draft = ready(draftOf(plan({
    instructions: [
      instruction('I1', 'fasting', '검사 전날 밤 9시부터 금식', { needs_review: true }),
      instruction('I2', 'bring', '신분증 지참'),
    ],
  })));
  const message = shareMessage(draft, false);
  assert.doesNotMatch(message, /금식/);
  assert.match(message, /• 신분증 지참/);
});

test('a long preparation list is shared whole in one message', () => {
  const instructions = Array.from({ length: 15 }, (_, index) => instruction(`I${index}`, 'bring', `준비물 ${index + 1}번을 가져오세요`));
  const message = shareMessage(ready(draftOf(plan({ instructions }))), true);
  assert.ok(message.length > 200);
  assert.match(message, /• 준비물 1번을 가져오세요/);
  assert.match(message, /• 준비물 15번을 가져오세요\n\n정확한/);
});

test('linked guide preparation is included and duplicates are shared once', () => {
  const linked = toPlanView({
    ...plan({ instructions: [
      instruction('L1', 'bring', '신분증 지참', { applies_to: null }),
      instruction('L2', 'caution', '검사 후 1시간 금식', { applies_to: null }),
    ] }),
    document_id: 'linked-guide',
  }).unlinkedInstructions;
  const draft = ready(draftOf(plan({ instructions: [instruction('I1', 'bring', '신분증 지참')] }), linked));
  const message = shareMessage(draft, false);
  assert.equal(message.match(/신분증 지참/g)?.length, 1);
  assert.match(message, /❗ 검사 후 1시간 금식\n• 신분증 지참/);
});

test('without preparation no empty block is left between the schedule and the footer', () => {
  const message = shareMessage(ready(draftOf(plan())), false);
  assert.doesNotMatch(message, /\n{3,}/);
  assert.ok(message.endsWith(`⏰ 오전 9:30\n\n${FOOTER}`));
});

test('turning the place option on without a place keeps the message the same', () => {
  const draft = ready(draftOf(plan({ hospital: null, location: null })));
  assert.equal(draft.place, null);
  assert.equal(shareMessage(draft, true), shareMessage(draft, false));
});

test('the hospital name is not repeated when the place already says it', () => {
  const draft = ready(draftOf(plan({ hospital: '가상병원', location: '가상병원' })));
  assert.equal(draft.place, '가상병원');
});

test('a start and end time are shown as a range and a missing time is explained', () => {
  const range = ready(draftOf(plan({ times: [{ start: '14:15', end: '15:00' }] })));
  assert.match(shareMessage(range, false), /^⏰ 오후 2:15 ~ 오후 3:00$/m);
  const none = ready(draftOf(plan({ times: [] })));
  assert.match(shareMessage(none, false), /^⏰ 시간은 아직 정해지지 않았어요$/m);
});

test('a schedule without a usable date asks for confirmation and shares no details', () => {
  for (const date of [null, '2026-02-30']) {
    assert.deepEqual(draftOf(plan({ date })), { status: 'review', message: REVIEW_MESSAGE });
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

test('a manual schedule shares its title but never its memo', () => {
  const draft = manual({ title: '정형외과 진료', memo: '비공개 메모', place: '본관 2층' });
  assert.equal(draft.status, 'ready');
  if (draft.status !== 'ready') return;
  for (const includePlace of [false, true]) {
    const message = shareMessage(draft, includePlace);
    assert.match(message, /^🩺 정형외과 진료$/m);
    assert.doesNotMatch(message, /비공개/);
  }
  assert.match(shareMessage(draft, true), /📍 본관 2층/);
});

test('a manual schedule includes the preparation of a linked guide', () => {
  const linked = toPlanView(plan({ instructions: [instruction('L1', 'fasting', '8시간 금식', { applies_to: null })] }))
    .unlinkedInstructions;
  const draft = manualShareDraft({
    id: 'manual-1', dateKey: '2026-12-04', time: null, title: '혈액검사', memo: null, place: null,
  }, linked);
  assert.equal(draft.status, 'ready');
  if (draft.status !== 'ready') return;
  assert.match(shareMessage(draft, false), /⏰ 시간은 아직 정해지지 않았어요\n\n❗ 8시간 금식\n\n/);
});

test('line breaks and repeated spaces in the title, place and preparation collapse to single spaces', () => {
  const draft = manual({ title: ' 정형외과\n 진료 ', place: '본관\n  2층   채혈실' });
  assert.equal(draft.status, 'ready');
  if (draft.status !== 'ready') return;
  assert.equal(draft.title, '정형외과 진료');
  assert.equal(draft.place, '본관 2층 채혈실');

  const event = ready(draftOf(plan({ instructions: [instruction('I1', 'bring', '신분증과\n  보험증')] })));
  assert.equal(event.instructions[0].text, '신분증과 보험증');
});

test('a manual place made of blanks is treated as no place', () => {
  const draft = manual({ place: ' \n\t ' });
  assert.equal(draft.status, 'ready');
  if (draft.status !== 'ready') return;
  assert.equal(draft.place, null);
});

test('list marks at the start of an instruction are not repeated after the share bullet', () => {
  const message = shareMessage(ready(draftOf(plan({ instructions: [
    instruction('i1', 'bring', '☞ 드시던 약, 수저, 슬리퍼'),
  ] }))), true);
  assert.match(message, /• 드시던 약, 수저, 슬리퍼/);
  assert.doesNotMatch(message, /☞/);
});
