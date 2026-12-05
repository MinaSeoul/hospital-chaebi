import type { ExtractionMeta, VisitEvent, VisitPlan } from '../../types/visitPlan';
import { validDate, validTime } from '../schedule/manualSchedule';
import { confirmInstructionContent } from './instructionReview';

export interface TimeEdit {
  index: number;
  start: string | null;
  end: string | null;
}

/** 날짜·시각·장소 말고 사용자가 고칠 수 있는 항목 */
export type DetailFieldKey = 'department' | 'exam_name';

export interface EventEdit {
  title?: string;
  dateKey?: string;
  location?: string | null;
  times?: TimeEdit[];
  /** 진료과·검사명을 고친 값 (null이면 비움) */
  details?: Partial<Record<DetailFieldKey, string | null>>;
  /**
   * 값은 그대로 두고 ‘원문과 같아요’로 확인만 한 항목.
   * 'date' · 'time:0' · 'location' · 'department' · 'exam_name' · 'instruction:<id>'
   */
  confirmed?: string[];
  /** 준비사항 문구를 고친 값: 안내 ID → 고친 문구. 원문은 서버 결과에 그대로 남는다. */
  instructionTexts?: Record<string, string>;
}

/** 금식·복약·주의사항은 틀린 문구가 그대로 퍼지면 위험하므로 앱에서 고치지 않는다. 나머지 준비사항 문구는 고칠 수 있다. */
const PROTECTED_INSTRUCTION_CATEGORIES = new Set(['fasting', 'medication', 'caution']);

export function canEditInstructionText(category: string): boolean {
  return !PROTECTED_INSTRUCTION_CATEGORIES.has(category);
}

export const MAX_INSTRUCTION_TEXT = 500;

export type DateEdits = Readonly<Record<string, EventEdit>>;

export function editKey(planId: string, eventId: string): string {
  return `${planId}:${eventId}`;
}

export function instructionEditKey(planId: string): string {
  return `${planId}:@instructions`;
}

export function validateEventEdit(edit: EventEdit, event?: VisitEvent): void {
  if (edit.title !== undefined && (typeof edit.title !== 'string' || !edit.title.trim())) {
    throw new Error('일정 이름을 입력해 주세요.');
  }
  if (edit.times !== undefined && !Array.isArray(edit.times)) throw new Error('시간을 확인해 주세요.');
  if (edit.dateKey !== undefined && !validDate(edit.dateKey)) throw new Error('날짜를 확인해 주세요.');
  if (edit.location !== undefined && edit.location !== null && typeof edit.location !== 'string') {
    throw new Error('장소를 확인해 주세요.');
  }
  for (const [key, value] of Object.entries(edit.details ?? {})) {
    if ((key !== 'department' && key !== 'exam_name') || (value !== null && typeof value !== 'string')) {
      throw new Error('고친 내용을 확인해 주세요.');
    }
  }
  if (edit.instructionTexts !== undefined) {
    const texts = edit.instructionTexts;
    if (!texts || typeof texts !== 'object' || Array.isArray(texts) || Object.values(texts).some(value =>
      typeof value !== 'string' || !value.trim() || value.length > MAX_INSTRUCTION_TEXT)) {
      throw new Error('고친 준비사항을 확인해 주세요.');
    }
  }
  if (edit.confirmed !== undefined && (!Array.isArray(edit.confirmed) || edit.confirmed.some(item => typeof item !== 'string'))) {
    throw new Error('확인한 항목을 찾을 수 없어요.');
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
  if (previous?.details || patch.details) merged.details = { ...previous?.details, ...patch.details };
  if (previous?.instructionTexts || patch.instructionTexts) merged.instructionTexts = { ...previous?.instructionTexts, ...patch.instructionTexts };
  if (previous?.confirmed || patch.confirmed) merged.confirmed = [...new Set([...(previous?.confirmed ?? []), ...(patch.confirmed ?? [])])];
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
  // 준비사항 확인은 안내문 전체에 걸려 있으므로, 이 안내문의 어느 일정에서 확인했든 함께 반영한다.
  const confirmationKeys = [instructionEditKey(plan.document_id),
    ...plan.events.map(event => editKey(plan.document_id, event.event_id))];
  const confirmedInstructions = new Set(confirmationKeys.flatMap(key => (edits[key]?.confirmed ?? [])
    .filter(item => item.startsWith('instruction:')).map(item => item.slice('instruction:'.length))));
  const editedTexts = Object.assign({}, ...confirmationKeys.map(key => edits[key]?.instructionTexts ?? {})) as Record<string, string>;
  const instructions = confirmedInstructions.size || Object.keys(editedTexts).length
    ? plan.instructions.map(item => {
      const text = editedTexts[item.instruction_id]?.trim();
      if (text && canEditInstructionText(item.category)) return { ...confirmInstructionContent(item), text };
      return confirmedInstructions.has(item.instruction_id) ? confirmInstructionContent(item) : item;
    })
    : plan.instructions;
  const events = plan.events.map(event => {
    const edit = edits[editKey(plan.document_id, event.event_id)];
    if (!edit) return event;
    const fields = { ...event.fields };
    if (edit.dateKey !== undefined) fields.date = { ...confirmed(fields.date), value: edit.dateKey };
    if (edit.location !== undefined) fields.location = { ...confirmed(fields.location), value: edit.location };
    for (const [key, value] of Object.entries(edit.details ?? {}) as [DetailFieldKey, string | null][]) {
      fields[key] = { ...fields[key], ...confirmed(fields[key]), value };
    }
    const ok = new Set(edit.confirmed ?? []);
    if (ok.has('date') && fields.date) fields.date = { ...fields.date, ...confirmed(fields.date) };
    for (const key of ['location', 'department', 'exam_name'] as const) {
      const field = fields[key];
      if (ok.has(key) && field) fields[key] = { ...field, ...confirmed(field) };
    }
    const times = [...event.times];
    for (const time of edit.times ?? []) {
      const source = times[time.index];
      if (!source && (times.length !== 0 || time.index !== 0)) continue;
      times[time.index] = {
        ...confirmed(source), kind: source?.kind ?? 'appointment', start: time.start, end: time.end,
      };
    }
    times.forEach((time, index) => {
      if (time && ok.has(`time:${index}`)) times[index] = { ...time, ...confirmed(time) };
    });
    return { ...event, fields, times };
  });
  return { ...plan, events, instructions };
}

function isRealDate(year: number, month: number, day: number): boolean {
  const d = new Date(Date.UTC(year, month - 1, day));
  return d.getUTCFullYear() === year && d.getUTCMonth() === month - 1 && d.getUTCDate() === day;
}

const WEEKDAYS = '일월화수목금토';

/**
 * 안내문 원문에 "11월 25일"처럼 연도 없이 적힌 날짜가 있으면, 달력에서 미리 골라 둘 날짜를 짐작한다.
 * 뒤에 "(화)"·"화요일"처럼 요일이 함께 적혀 있으면, 그 요일과 맞는 연도 중 오늘에 가장 가까운 해를 고른다.
 * (이미 지난 날짜여도 요일이 맞는 해를 우선한다. 요일이 없거나 맞는 해가 없으면 오늘 기준으로 가장 가까운 앞날로 잡고,
 * 이미 지났으면 다음 해로 한다.) 어디까지나 처음 선택값일 뿐이고, 사용자가 확인해야 확정된다. 찾지 못하면 null.
 */
export function guessDateFromText(text: string, today: Date): string | null {
  const m = /(\d{1,2})\s*월\s*(\d{1,2})\s*일\s*(?:\(\s*([일월화수목금토])\s*\)|([일월화수목금토])\s*요일)?/.exec(text);
  if (!m) return null;
  const month = Number(m[1]);
  const day = Number(m[2]);
  const weekday = m[3] ?? m[4];
  const key = (year: number) => `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
  const todayStart = new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime();
  if (weekday) {
    const matching = [-1, 0, 1, 2].map(offset => today.getFullYear() + offset)
      .filter(year => isRealDate(year, month, day) && WEEKDAYS[new Date(year, month - 1, day).getDay()] === weekday)
      .sort((a, b) => Math.abs(new Date(a, month - 1, day).getTime() - todayStart) - Math.abs(new Date(b, month - 1, day).getTime() - todayStart));
    if (matching.length) return key(matching[0]);
  }
  let year = today.getFullYear();
  if (!isRealDate(year, month, day)) return null;
  if (new Date(year, month - 1, day).getTime() < todayStart) year += 1;
  if (!isRealDate(year, month, day)) return null;
  return key(year);
}
