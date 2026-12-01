import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { Field, VisitPlan } from '../../../types/visitPlan';
import { toPlanView } from '../viewModel';
import { toReview } from '../reviewInfo';
import { displayGroups, eventReviewKeys, eventTimeLabel } from '../eventDisplay';
import { groupByDay } from '../dayGroups';
import { buildReadContent } from '../readLines';
import { draftFromEvent, toDates } from '../../calendar/phoneEventDraft';
import { groupSchedules } from '../../schedule/groupSchedules';
import type { ScheduleItem } from '../../schedule/useSchedules';

const IMAGE = '11111111-1111-4111-8111-111111111111_p01';
function example(): VisitPlan {
  const plan: VisitPlan = JSON.parse(readFileSync(resolve(process.cwd(), '../schema/examples/EX_NORMAL_001_v1_final_evidence_review.json'), 'utf8'));
  plan.document.pages = [{ number: 1, masked_image_id: IMAGE }];
  const field = (value: string, id: string): Field => ({ value, evidence_ids: [id], confidence: .99,
    needs_review: false, review_reason: null, status: 'extracted' });
  plan.events = ['CBC', 'LDL', 'Liver Panel', 'CA 15-3', 'MRI'].map((name, n) => ({
    event_id: `a${n}`, kind: 'exam', times: [], fields: {
      exam_name: field(name, `name${n}`), date: field('2027-03-02', 'date'),
      location: field(n === 4 ? '영상의학과' : '본관 2층 채혈실', `place${n}`),
    },
  }));
  plan.evidence = plan.events.flatMap(event => Object.values(event.fields).map(value => ({
    id: value!.evidence_ids[0], page: 1, text: value!.value!, bbox: null, source: 'printed',
  }))).filter((e, index, all) => all.findIndex(other => other.id === e.id) === index);
  plan.instructions = [{ instruction_id: 'fast', category: 'fasting', text: '12시간 공복 후 채혈',
    condition: null, timing: null, applies_to: ['a1'], confidence: .9, status: 'extracted',
    evidence_ids: ['fasting'], needs_review: false, review_reason: null }];
  plan.evidence.push({ id: 'fasting', page: 1, text: plan.instructions[0].text, bbox: null, source: 'printed' });
  return plan;
}

test('검사 원본과 개별 준비사항을 보존하고 채혈 목록만 묶는다', () => {
  const plan = example(), before = structuredClone(plan), view = toPlanView(plan);
  const groups = displayGroups(view.events);
  assert.deepEqual(groups.map(group => group.length), [4, 1]);
  assert.deepEqual(groups.flat().map(event => event.id), view.events.map(event => event.id));
  assert.deepEqual(view.events.filter(event => event.instructions.length).map(event => event.id), ['a1']);
  assert.equal(view.events.length, 5);
  assert.deepEqual(plan, before);
});

test('날짜별 목록 안에서도 채혈 그룹과 시각 미기재 상태를 유지한다', () => {
  const plan = example();
  plan.events.push({ ...structuredClone(plan.events[0]), event_id: 'later',
    fields: { ...plan.events[0].fields, date: { ...plan.events[0].fields.date!, value: '2027-03-03' } } });
  const days = groupByDay(toPlanView(plan).events);
  assert.deepEqual(days.map(day => displayGroups(day.events).map(group => group.length)), [[4, 1], [1]]);
  assert.ok(days.flatMap(day => day.events).every(event => eventTimeLabel(event) === '시각 미기재'));
  assert.ok(days.flatMap(day => day.events).every(event => event.reviewCount === 0));
});

test('날짜·장소·출처·회차·시각이 다르거나 불확실하면 따로 표시한다', () => {
  for (const change of [
    (p: VisitPlan) => { p.events[1].fields.date!.value = '2027-03-03'; },
    (p: VisitPlan) => { p.events[1].fields.date!.value = null; },
    (p: VisitPlan) => { p.events[1].fields.location!.value = '별관 2층 채혈실'; },
    (p: VisitPlan) => { p.events[1].fields.location!.needs_review = true; },
    (p: VisitPlan) => { p.events[1].fields.exam_name!.value = 'LDL 재채혈'; },
    (p: VisitPlan) => { p.events[1].times = [{ kind: 'appointment', start: '09:00', end: null,
      confidence: .99, status: 'extracted', needs_review: false, review_reason: null, evidence_ids: [] }]; },
    (p: VisitPlan) => { p.evidence.find(e => e.id === 'name1')!.page = 2;
      p.document.pages.push({ number: 2, masked_image_id: IMAGE.replace('_p01', '_p02') }); },
  ]) {
    const plan = example(); change(plan);
    assert.equal(displayGroups(toPlanView(plan).events).find(group => group.some(e => e.id === 'a1'))!.length, 1);
  }
});

test('동일 장소·시각의 CT와 MRI는 채혈 묶음으로 표시하지 않는다', () => {
  const plan = example();
  plan.events.forEach(event => { event.fields.location!.value = '본관 영상의학과'; });
  assert.equal(displayGroups(toPlanView(plan).events).length, 5);
});

test('일정 수정·삭제·선택 해제 시 남은 항목으로 표시 묶음을 다시 계산한다', () => {
  const plan = example(), view = toPlanView(plan);
  assert.equal(displayGroups(view.events.filter(e => ['a0', 'a1'].includes(e.id)))[0].length, 2);
  assert.equal(displayGroups(view.events.filter(e => e.id === 'a0'))[0].length, 1);
  assert.equal(displayGroups([]).length, 0);
  const changed = toPlanView(plan, { [`${plan.document_id}:a1`]: { location: '별관 채혈실' } });
  assert.equal(displayGroups(changed.events).find(group => group.some(e => e.id === 'a1'))!.length, 1);
  assert.equal(plan.events[1].fields.location!.value, '본관 2층 채혈실');
});

test('시각 미기재는 인식 오류와 구분하고 달력에 임의 예약 시각을 만들지 않는다', () => {
  const view = toPlanView(example()), event = view.events[0];
  assert.equal(eventTimeLabel(event), '시각 미기재');
  assert.equal(event.reviewCount, 0);
  const draft = draftFromEvent(event, view.hospital);
  assert.ok(draft.ok);
  assert.equal(draft.draft.startTime, null);
  assert.equal(toDates(draft.draft)!.allDay, true);
  assert.ok(buildReadContent(view, 'event:a0').lines.includes('안내문에 시각이 적혀 있지 않아요.'));
  const bad = { ...event, times: [{ label: '예약 시간', text: null, evidence: [],
    review: toReview({ needs_review: true, review_reason: 'illegible' }) }] };
  assert.equal(eventTimeLabel(bad), '시간 확인 필요');
});

test('홈·달력용 묶음은 개별 일정 후보를 변경하거나 대표 준비사항을 전체에 복사하지 않는다', () => {
  const view = toPlanView(example());
  const items: ScheduleItem[] = view.events.map(event => ({
    key: event.id, kind: 'document', planId: 'plan', eventId: event.id, manualId: null,
    dateKey: event.dateKey, dateText: event.dateText, timeText: null, title: event.title,
    place: event.details.find(d => d.key === 'location')!.text, hospital: view.hospital,
    sourceLabel: '안내문', kindLabel: '검사', important: event.instructions[0]?.text ?? null,
    reviewCount: event.reviewCount, sortKey: '2027-03-02', displayGroupKey: event.displayGroupKey,
  }));
  const before = structuredClone(items), grouped = groupSchedules(items);
  assert.equal(grouped.length, 2);
  assert.equal(grouped[0].groupMembers!.length, 4);
  assert.equal(grouped[0].linkCandidate, undefined);
  assert.ok(!grouped[0].important?.includes('12시간'));
  assert.deepEqual(items, before);
  const withCommonWarning = items.map(item => ({ ...item, reviewCount: 1, reviewKeys: ['plan:instruction:common'] }));
  assert.equal(groupSchedules(withCommonWarning)[0].reviewCount, 1);
  withCommonWarning[1].reviewKeys.push('plan:instruction:only-ldl');
  withCommonWarning[1].reviewCount++;
  assert.equal(groupSchedules(withCommonWarning)[0].reviewCount, 2);
});

test('묶음의 확인 개수는 공통 안내를 한 번만 세고 각 검사 경고는 보존한다', () => {
  const plan = example();
  plan.instructions[0].applies_to = ['a0', 'a1'];
  plan.instructions[0].needs_review = true;
  plan.instructions[0].review_reason = 'low_confidence';
  plan.events[1].fields.location!.needs_review = true;
  const events = toPlanView(plan).events;
  assert.deepEqual(eventReviewKeys(events[0]), ['instruction:fast']);
  assert.deepEqual(eventReviewKeys(events[1]), ['a1:location', 'instruction:fast']);
});
