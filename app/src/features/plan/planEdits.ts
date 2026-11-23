import type { ExtractionMeta, VisitEvent, VisitPlan } from '../../types/visitPlan';
import { validDate, validTime } from '../schedule/manualSchedule';

export interface TimeEdit {
  index: number;
  start: string | null;
  end: string | null;
}

export interface EventEdit {
  dateKey?: string;
  location?: string | null;
  times?: TimeEdit[];
}

export type DateEdits = Readonly<Record<string, EventEdit>>;

export function editKey(planId: string, eventId: string): string {
  return `${planId}:${eventId}`;
}

export function validateEventEdit(edit: EventEdit, event?: VisitEvent): void {
  if (edit.times !== undefined && !Array.isArray(edit.times)) throw new Error('시간을 확인해 주세요.');
  if (edit.dateKey !== undefined && !validDate(edit.dateKey)) throw new Error('날짜를 확인해 주세요.');
  if (edit.location !== undefined && edit.location !== null && typeof edit.location !== 'string') {
    throw new Error('장소를 확인해 주세요.');
  }
  const seen = new Set<number>();
  for (const time of edit.times ?? []) {
    if (!time || !Number.isInteger(time.index) || time.index < 0 || seen.has(time.index)
      || (event && time.index >= Math.max(1, event.times.length))) throw new Error('수정할 시간을 찾을 수 없어요.');
    seen.add(time.index);
    if (!validTime(time.start) || !validTime(time.end)) throw new Error('시간을 확인해 주세요.');
    if (time.end && (!time.start || time.end <= time.start)) throw new Error('종료 시간은 시작 시간보다 늦게 정해 주세요.');
  }
}

export function mergeEventEdit(previous: EventEdit | undefined, patch: EventEdit): EventEdit {
  const times = new Map((previous?.times ?? []).map(time => [time.index, time]));
  for (const time of patch.times ?? []) times.set(time.index, time);
  const merged = { ...previous, ...patch };
  if (times.size) merged.times = [...times.values()].sort((a,b) => a.index - b.index);
  return merged;
}

function confirmed(source?: ExtractionMeta): ExtractionMeta {
  return {
    confidence: null, status: 'user_confirmed', evidence_ids: source?.evidence_ids ?? [],
    needs_review: false, review_reason: null,
  };
}

// 원문과 서버 결과는 보존하고, 화면·알림에 사용할 값만 덧씌운다.
export function applyDateEdits(plan: VisitPlan, edits: DateEdits): VisitPlan {
  if (Object.keys(edits).length === 0) return plan;
  const events = plan.events.map(event => {
    const edit = edits[editKey(plan.document_id, event.event_id)];
    if (!edit) return event;
    const fields = { ...event.fields };
    if (edit.dateKey !== undefined) fields.date = { ...confirmed(fields.date), value: edit.dateKey };
    if (edit.location !== undefined) fields.location = { ...confirmed(fields.location), value: edit.location };
    const times = [...event.times];
    for (const time of edit.times ?? []) {
      const source = times[time.index];
      if (!source && (times.length !== 0 || time.index !== 0)) continue;
      times[time.index] = {
        ...confirmed(source), kind: source?.kind ?? 'appointment', start: time.start, end: time.end,
      };
    }
    return { ...event, fields, times };
  });
  return { ...plan, events };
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
