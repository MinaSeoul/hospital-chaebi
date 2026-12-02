import assert from 'node:assert/strict';
import test from 'node:test';
import { recommendGuideSchedule } from '../guideRecommendation';
import type { PlanView } from '../viewModel';

const view: PlanView = {
  planId: 'guide', hospital: '가상병원', events: [], unlinkedInstructions: [], contacts: [],
  reviewCount: 2, outOfScope: false, mixed: false,
  linkableInstructions: ['물을 마시지 마십시오.', '당뇨가 있는 경우 병원에 문의하세요.'].map((text, i) => ({
    id: `i${i}`, categoryLabel: '준비', important: true, group: 'keep', text: `위내시경 검사 안내\n${text}`,
    condition: null, review: { needsReview: true, kind: 'link', label: '일정 선택', message: null },
    evidence: [{ id: 'h', text: '위내시경 검사 안내', page: 1, bbox: null, sourceLabel: '인쇄' }],
  })),
};
const schedule = { key: 'event', planId: 'reservation', hospital: '가상병원', examName: '위내시경',
  dateKey: '2026-12-10', dateNeedsReview: false };

test('확인된 같은 병원·검사 일정 하나만 추천하고 안내·조건을 바꾸지 않는다', () => {
  const original = structuredClone(view);
  assert.equal(recommendGuideSchedule(view, [schedule], '2026-11-29'), 'event');
  assert.deepEqual(view, original);
});

test('다른 병원·검사, 과거·불확실한 날짜와 중복 예약은 추천하지 않는다', () => {
  for (const changes of [{ hospital: '다른병원' }, { examName: '진정 위내시경' },
    { examName: null }, { dateKey: '2026-11-28' }, { dateNeedsReview: true },
    { dateNeedsReview: undefined }, { planId: 'guide' }]) {
    assert.equal(recommendGuideSchedule(view, [{ ...schedule, ...changes }], '2026-11-29'), null);
  }
  assert.equal(recommendGuideSchedule(view, [schedule, { ...schedule, key: 'second' }], '2026-11-29'), null);
});

test('본문·가정 조건의 검사명만으로 전체 안내를 묶지 않는다', () => {
  for (const text of ['위내시경인 경우 물을 마시지 마십시오.', '위내시경이 아닌 경우 안내\n물을 마시지 마십시오.',
    '대장내시경 검사 안내\n물을 마시지 마십시오.', '준비 안내\n물을 마시지 마십시오.']) {
    const mixed = structuredClone(view);
    mixed.linkableInstructions[1].text = text;
    assert.equal(recommendGuideSchedule(mixed, [schedule], '2026-11-29'), null);
  }
});

test('근거 없는 제목·본문 확인 항목은 자동 선택하지 않는다', () => {
  const unread = structuredClone(view);
  unread.linkableInstructions[0].review.kind = 'content';
  assert.equal(recommendGuideSchedule(unread, [schedule], '2026-11-29'), null);
  unread.linkableInstructions[0].review.kind = 'link';
  unread.linkableInstructions[0].evidence = [];
  assert.equal(recommendGuideSchedule(unread, [schedule], '2026-11-29'), null);
});

test('명시된 검사일과 검사 조건은 이름만으로 다른 예약에 연결하지 않는다', () => {
  for (const [text, condition] of [
    ['위내시경 검사 안내\n검사일 2026-12-08', null],
    ['위내시경 검사 안내\n12월 8일 검사', null],
    ['위내시경 검사 안내\n12/08 검사', null],
    ['위내시경 검사 안내\n오전 검사인 경우', '오전 검사인 경우'],
    ['위내시경 검사 안내\n대장내시경을 함께 하는 경우', '대장내시경을 함께 하는 경우'],
  ]) {
    const constrained = structuredClone(view);
    Object.assign(constrained.linkableInstructions[0], { text, condition });
    assert.equal(recommendGuideSchedule(constrained, [schedule], '2026-11-29'), null);
  }
  const patient = structuredClone(view);
  patient.linkableInstructions[1].condition = '당뇨가 있는 경우';
  assert.equal(recommendGuideSchedule(patient, [schedule], '2026-11-29'), 'event');
});
