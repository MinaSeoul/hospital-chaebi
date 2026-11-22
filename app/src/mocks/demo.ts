import type { VisitPlan } from '../types/visitPlan';
import exNormal001 from './EX_NORMAL_001.json';

/**
 * 시연용 가상 일정: 앱에서 "다가오는 일정"이 어떻게 보이는지 확인하기 위한 목 데이터.
 * 예시 JSON(EX_NORMAL_001)의 구성은 그대로 두고, 날짜와 그 날짜가 적힌 원문 구절만 바꿨다.
 * 실제 병원 데이터가 아니다.
 *   - 검사: 2026년 11월 28일 (토), 예약 시간은 예시 그대로 11:05
 *   - 다음 진료: 2026년 12월 7일 (월), 예약 시간은 예시 그대로 13:30
 */
export const DEMO_MOCK_ID = 'EX_DEMO_1128';

function buildDemoPlan(): VisitPlan {
  const plan = JSON.parse(JSON.stringify(exNormal001)) as VisitPlan;
  plan.document_id = DEMO_MOCK_ID;

  const exam = plan.events.find((e) => e.event_id === 'a1');
  const next = plan.events.find((e) => e.event_id === 'a2');
  if (exam?.fields.date) exam.fields.date.value = '2026-11-28';
  if (next?.fields.date) next.fields.date.value = '2026-12-07';

  for (const ev of plan.evidence) {
    if (ev.id === 'e1') ev.text = '예약일시: 2026년11월28일(토요일)';
    if (ev.id === 'e6') ev.text = '재진일: 2026-12-07 13:30';
  }
  return plan;
}

export const demoPlan = buildDemoPlan();
