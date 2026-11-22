import type { VisitPlan } from '../types/visitPlan';
import exNormal001 from './EX_NORMAL_001.json';

/**
 * 개발용 목 데이터: 값이 빠졌거나 확인이 필요한 상태를 화면에서 점검하기 위한 것이다.
 * 예시 JSON(EX_NORMAL_001)에서 값을 빼거나 확인 필요 표시만 바꿔 만들며,
 * 새로운 병원 정보나 날짜·시간을 만들어 넣지 않는다. 실제 병원 데이터가 아니다.
 */
function derive(documentId: string, edit: (plan: VisitPlan) => void): VisitPlan {
  const plan = JSON.parse(JSON.stringify(exNormal001)) as VisitPlan;
  plan.document_id = documentId;
  edit(plan);
  return plan;
}

/** 1) 첫 일정의 날짜·시간·장소가 없는 경우 */
const missingDateTime = derive('EX_MISSING_001', (plan) => {
  const exam = plan.events.find((e) => e.event_id === 'a1');
  if (!exam) return;
  delete exam.fields.date;
  delete exam.fields.location;
  exam.times.forEach((t) => {
    t.start = null;
  });
});

/** 2) 확인이 필요한 항목이 많은 경우 (알 수 없는 사유 값 포함) */
const manyReviews = derive('EX_REVIEW_001', (plan) => {
  plan.instructions.forEach((item, index) => {
    item.needs_review = true;
    item.review_reason = index === 0 ? 'unknown_reason_for_test' : 'insufficient_evidence';
  });
  plan.contacts.forEach((contact) => {
    contact.needs_review = true;
    contact.review_reason = 'insufficient_evidence';
  });
});

/** 3) 일정을 찾지 못해 안내만 남은 경우 (병원 이름도 없음) */
const noEvents = derive('EX_EMPTY_001', (plan) => {
  plan.events = [];
  plan.document.hospital = null;
});

export const variantPlans: Record<string, VisitPlan> = {
  [missingDateTime.document_id]: missingDateTime,
  [manyReviews.document_id]: manyReviews,
  [noEvents.document_id]: noEvents,
};

/** 시작 화면의 개발용 링크 목록 */
export const VARIANT_LINKS: { id: string; label: string }[] = [
  { id: missingDateTime.document_id, label: '날짜·시간·장소 누락' },
  { id: manyReviews.document_id, label: '확인 필요 항목 많음' },
  { id: noEvents.document_id, label: '일정 없음 (안내만)' },
];
