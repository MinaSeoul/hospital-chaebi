import type { VisitPlan } from '../../types/visitPlan';

/**
 * 사용자가 직접 확인해 정한 값을 안내문 결과에 덧씌운다. (순수 계산)
 * 서버가 준 결과(VisitPlan)는 바꾸지 않고, 화면용 모델을 만들기 직전에 한 번 적용한다.
 */
export interface ConfirmedDate {
  /** "YYYY-MM-DD" */
  dateKey: string;
}

export type DateEdits = Readonly<Record<string, ConfirmedDate>>;

/** 일정 하나의 수정 키 */
export function editKey(planId: string, eventId: string): string {
  return `${planId}:${eventId}`;
}

/** 확인한 날짜를 일정의 날짜 칸에 넣는다. 사용자가 확인했으므로 "확인 필요"는 해제한다. */
export function applyDateEdits(plan: VisitPlan, edits: DateEdits): VisitPlan {
  if (Object.keys(edits).length === 0) return plan;
  let changed = false;
  const events = plan.events.map((event) => {
    const edit = edits[editKey(plan.document_id, event.event_id)];
    if (!edit) return event;
    changed = true;
    return {
      ...event,
      fields: {
        ...event.fields,
        date: {
          value: edit.dateKey,
          confidence: null,
          status: 'user_confirmed',
          evidence_ids: event.fields.date?.evidence_ids ?? [],
          needs_review: false,
          review_reason: null,
        },
      },
    };
  });
  return changed ? { ...plan, events } : plan;
}

function isRealDate(year: number, month: number, day: number): boolean {
  const d = new Date(Date.UTC(year, month - 1, day));
  return d.getUTCFullYear() === year && d.getUTCMonth() === month - 1 && d.getUTCDate() === day;
}

/**
 * 안내문 원문에 "11월 25일"처럼 연도 없이 적힌 날짜가 있으면, 달력에서 미리 골라 둘 날짜를 짐작한다.
 * 연도는 오늘 기준으로 가장 가까운 앞날로 잡는다. (이미 지난 날짜면 다음 해) 어디까지나 처음 선택값일 뿐이고,
 * 사용자가 확인해야 확정된다. 찾지 못하면 null.
 */
export function guessDateFromText(text: string, today: Date): string | null {
  const m = /(\d{1,2})\s*월\s*(\d{1,2})\s*일/.exec(text);
  if (!m) return null;
  const month = Number(m[1]);
  const day = Number(m[2]);
  let year = today.getFullYear();
  if (!isRealDate(year, month, day)) return null;
  const todayStart = new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime();
  if (new Date(year, month - 1, day).getTime() < todayStart) year += 1;
  if (!isRealDate(year, month, day)) return null;
  return `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
}
