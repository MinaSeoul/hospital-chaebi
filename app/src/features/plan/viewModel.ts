/** VisitPlan을 화면 모델로 변환한다. 누락값과 상대 시각은 추정하지 않는다. */
import type {
  Candidate,
  Contact,
  Evidence,
  Field,
  Instruction,
  VisitEvent,
  VisitPlan,
} from '../../types/visitPlan';
import { applyDateEdits, editKey, type DateEdits } from './planEdits';
import { candidateSourceLabel, documentOfPage, type DocumentOfPage } from './candidateSource';

import { toReview, type ReviewInfo } from './reviewInfo';
import { instructionReviews, needsInstructionLink, resolveInstructionLink } from './instructionReview';
import { resolveEvidenceImage, type EvidenceImageRef } from './evidenceImage';
import { fastingNotRequired, isInformationalInstruction, needsInstructionAction, referenceTitle } from './instructionAttention';
import { bloodTestGroupKey, withInstructionReviewCounts } from './eventDisplay';

type LinkedEvidence = Evidence & { image: EvidenceImageRef | null };

/* ───────── 화면용 타입 ───────── */

export type { ReviewInfo } from './reviewInfo';

export interface EvidenceView {
  id: string;
  text: string;
  /** 인쇄 / 손글씨 */
  sourceLabel: string | null;
  /** 결과의 몇 번째 장(document.pages[].number)에서 읽었는지 */
  page: number | null;
  /** 그 장의 가린 사진 안 위치 [왼쪽, 위, 오른쪽, 아래] (0~1). 모르면 null */
  bbox: [number, number, number, number] | null;
  image?: EvidenceImageRef | null;
}

export interface FieldView {
  /** 원래 항목 이름 (department · location · exam_name) */
  key: string;
  label: string;
  /** 값이 없으면 null (화면에서 "확인이 필요해요"로 표시) */
  text: string | null;
  review: ReviewInfo;
  evidence: EvidenceView[];
}

export interface TimeView {
  label: string;
  text: string | null;
  review: ReviewInfo;
  evidence: EvidenceView[];
}

export type InstructionGroup = 'keep' | 'prepare' | 'know';

export interface InstructionView {
  id: string;
  notApplicable?: boolean;
  originalTargetKeys?: string[];
  category?: Instruction['category'];
  categoryLabel: string;
  /** 금식·복약·주의사항처럼 꼭 지켜야 하는 항목 */
  important: boolean;
  group: InstructionGroup;
  text: string;
  /** "해당하는 경우" 조건. 없으면 null */
  condition: string | null;
  review: ReviewInfo;
  contentReview?: ReviewInfo;
  linkReview?: ReviewInfo;
  evidence: EvidenceView[];
  referenceTitle?: string | null;
  informational?: boolean;
}

/** 값이 두 가지 이상으로 읽힐 때의 후보 하나 */
export interface CandidateView {
  /** 일정에 넣을 수 있는 값. 형식이 올바르지 않으면 null */
  value: string | null;
  /** 화면에 보여 줄 값 (날짜·시간은 읽기 쉽게 바꾼 것) */
  text: string;
  /** 원문 표기. 위 값과 같으면 null */
  rawText: string | null;
  /** 손글씨 / 체크 표시 / 지운 글씨 */
  markLabel: string;
  /** 사용자가 골라서 일정에 넣을 수 있는지 */
  selectable: boolean;
  evidence: EvidenceView[];
}

/** 골랐을 때 일정의 어느 값에 넣을지. null이면 보여 주기만 한다. */
export type CandidatePick = { kind: 'date' } | { kind: 'time'; index: number } | { kind: 'location' }
  | { kind: 'detail'; key: 'department' | 'exam_name' } | null;

export interface CandidateGroup {
  id: string;
  label: string;
  pick: CandidatePick;
  candidates: CandidateView[];
}

export interface EventView {
  id: string;
  displayGroupKey?: string | null;
  kindLabel: string;
  title: string;
  examName?: FieldView | null;
  /** 날짜 묶음의 기준 값 "YYYY-MM-DD". 값이 없거나 형식이 맞지 않으면 null */
  dateKey: string | null;
  /** 첫 번째 시각의 원래 값 "HH:MM" (정렬·달력 등록용). 없으면 null */
  startTime: string | null;
  /** 그 시각의 끝 "HH:MM". 없으면 null */
  endTime: string | null;
  /** 예: "4월 17일 (월)". 값이 없으면 null */
  dateText: string | null;
  /** 예: "2023년" */
  yearText: string | null;
  dateReview: ReviewInfo;
  dateEvidence: EvidenceView[];
  times: TimeView[];
  /** 일정 카드에 이미 보이거나 값이 비어서 확인을 따로 묻지 않는 시각의 순번 */
  unaskedTimes?: number[];
  /** 진료과·장소 등 날짜·시각 외 항목. 데이터에 있는 항목만 포함한다. */
  details: FieldView[];
  /** 이 일정에 연결된 준비사항 */
  instructions: InstructionView[];
  /** 이 일정에서 확인이 필요한 항목 수 */
  reviewCount: number;
  sharedReviewCount: number;
  /** 값이 갈려 정하지 못한 항목의 후보. 후보가 없으면 빈 목록 */
  candidateGroups: CandidateGroup[];
}

export type ContactEdits = Readonly<Record<string, string>>;

export interface ContactView {
  key: string;
  evidence: EvidenceView[];
  label: string;
  value: string;
  review: ReviewInfo;
}

export interface PlanView {
  planId: string;
  hospital: string | null;
  /** 안내문 제목. 없으면 null */
  title?: string | null;
  events: EventView[];
  /** 특정 일정에 연결하지 않은 준비·공통·생활 안내 */
  unlinkedInstructions: InstructionView[];
  /** 연결을 확인하거나 바꿀 수 있는 준비 안내 */
  linkableInstructions: InstructionView[];
  contacts: ContactView[];
  /** 문서 전체에서 확인이 필요한 항목 수 */
  reviewCount: number;
  /** 병원 안내문이 아니라고 판단된 문서 (일정이 없을 수 있다) */
  outOfScope: boolean;
  /** 여러 종류의 안내문이 섞인 문서 */
  mixed: boolean;
}

/* ───────── 라벨 ───────── */

const EVENT_KIND_LABEL: Record<string, string> = {
  clinic: '진료',
  exam: '검사',
  surgery: '수술',
  next_visit: '다음 진료',
  admission: '입원',
  other: '일정',
};

const TIME_KIND_LABEL: Record<string, string> = {
  appointment: '예약 시간',
  check_in: '접수 시간',
  arrive_by: '도착 시간',
  unknown: '시간',
};

/** 일정 시작으로 삼을 시각의 우선순위. 도착·접수 시각은 병원에 가야 하는 시각이지 일정 시작이 아니다. */
const START_PRIORITY = ['appointment', 'check_in', 'arrive_by'];

const CATEGORY_LABEL: Record<string, string> = {
  arrival: '접수·도착',
  fasting: '금식',
  medication: '복약',
  bring: '준비물',
  caution: '주의사항',
  care: '생활 안내',
};

const IMPORTANT_CATEGORIES = new Set(['fasting', 'medication', 'caution']);
const PREPARE_CATEGORIES = new Set(['bring', 'arrival']);

const FIELD_LABEL: Record<string, string> = {
  department: '진료과',
  exam_name: '검사명',
  location: '장소',
};

/** 화면에 표시할 순서 (date, exam_name은 별도 영역에서 표시) */
const DETAIL_ORDER = ['department', 'location'] as const;

const SOURCE_LABEL: Record<string, string> = {
  printed: '인쇄',
  handwritten: '손글씨',
  checkbox: '체크 표시',
};

const MARK_LABEL: Record<string, string> = {
  printed: '인쇄',
  handwritten: '손글씨',
  checkbox: '체크 표시',
  crossed_out: '지운 글씨',
  unknown: '종류를 알 수 없음',
};

/* ───────── 포맷 ───────── */

const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토'];

/** "YYYY-MM-DD" → { dateText: "4월 17일 (월)", yearText: "2023년" }. 형식이 다르면 null */
export function formatDate(value: string | null): { dateText: string; yearText: string } | null {
  if (!value) return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!m) return null;
  const [year, month, day] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const d = new Date(Date.UTC(year, month - 1, day));
  // 존재하지 않는 날짜(예: 2월 30일)는 표시하지 않는다.
  if (d.getUTCFullYear() !== year || d.getUTCMonth() !== month - 1 || d.getUTCDate() !== day) {
    return null;
  }
  return {
    dateText: `${month}월 ${day}일 (${WEEKDAYS[d.getUTCDay()]})`,
    yearText: `${year}년`,
  };
}

/** "HH:MM" → "오전 11:05" / "오후 1:30". 형식이 다르면 null */
export function formatTime(value: string | null): string | null {
  if (!value) return null;
  const m = /^(\d{2}):(\d{2})$/.exec(value);
  if (!m) return null;
  const h = Number(m[1]);
  const min = m[2];
  if (h > 23 || Number(min) > 59) return null;
  const period = h < 12 ? '오전' : '오후';
  const h12 = h % 12 === 0 ? 12 : h % 12;
  return `${period} ${h12}:${min}`;
}

/* ───────── 변환 ───────── */

function toEvidence(ids: string[], byId: Map<string, LinkedEvidence>): EvidenceView[] {
  const out: EvidenceView[] = [];
  for (const id of ids) {
    const e = byId.get(id);
    if (!e) continue;
    out.push({ id: e.id, text: e.text, sourceLabel: SOURCE_LABEL[e.source] ?? null,
      page: Number.isInteger(e.page) ? e.page : null, bbox: e.bbox ?? null, image: e.image });
  }
  return out;
}

function toFieldView(key: string, f: Field, byId: Map<string, LinkedEvidence>): FieldView {
  return {
    key,
    label: FIELD_LABEL[key] ?? key,
    text: f.value && f.value.trim() !== '' ? f.value : null,
    review: toReview(f, toEvidence(f.evidence_ids, byId).length > 0),
    evidence: toEvidence(f.evidence_ids, byId),
  };
}

function toTimeView(t: VisitEvent['times'][number], byId: Map<string, LinkedEvidence>): TimeView {
  const start = formatTime(t.start);
  const end = formatTime(t.end);
  const text = start && end ? `${start} ~ ${end}` : start;
  return {
    label: TIME_KIND_LABEL[t.kind] ?? '시간',
    text: text ?? null,
    review: toReview(t, toEvidence(t.evidence_ids, byId).length > 0),
    evidence: toEvidence(t.evidence_ids, byId),
  };
}

function toInstructionView(i: Instruction, byId: Map<string, LinkedEvidence>): InstructionView {
  const informational = isInformationalInstruction(i);
  const important = IMPORTANT_CATEGORIES.has(i.category) && !informational && !fastingNotRequired(i);
  return {
    id: i.instruction_id,
    categoryLabel: CATEGORY_LABEL[i.category] ?? '안내',
    category: i.category,
    important,
    group: informational || fastingNotRequired(i) ? 'know' : important ? 'keep' : PREPARE_CATEGORIES.has(i.category) ? 'prepare' : 'know',
    text: i.text,
    condition: i.condition && i.condition.trim() !== '' ? i.condition : null,
    ...instructionReviews(i, toEvidence(i.evidence_ids, byId).length > 0),
    evidence: toEvidence(i.evidence_ids, byId),
    referenceTitle: referenceTitle(i, [...byId.values()]),
    informational,
  };
}

function toCandidateViews(
  candidates: Candidate[] | null | undefined,
  pick: CandidatePick,
  byId: Map<string, LinkedEvidence>,
  docOf: DocumentOfPage = () => null,
): CandidateView[] {
  const out: CandidateView[] = [];
  for (const c of candidates ?? []) {
    const value = c.value && c.value.trim() !== '' ? c.value : null;
    let shown: string | null = null;
    if (value && pick?.kind === 'date') {
      const d = formatDate(value);
      shown = d ? `${d.yearText} ${d.dateText}` : null;
    } else if (value && pick?.kind === 'time') {
      shown = formatTime(value);
    } else if (value && (pick?.kind === 'location' || pick?.kind === 'detail')) {
      shown = value;
    }
    // 고를 수 있는 값은 형식이 올바른 것만. 그 밖은 원문만 보여 준다.
    const selectable = pick !== null && shown !== null;
    const raw = c.raw_text && c.raw_text.trim() !== '' ? c.raw_text : null;
    const text = shown ?? value ?? raw ?? '읽을 수 없어요';
    const evidence = toEvidence(c.evidence_ids ?? [], byId);
    const mark = c.mark && c.mark !== 'unknown' ? MARK_LABEL[c.mark] ?? null : null;
    out.push({
      value: selectable ? value : null,
      text,
      rawText: raw && raw !== text ? raw : null,
      markLabel: candidateSourceLabel(mark, evidence.map((ev) => ev.page), docOf) || MARK_LABEL.unknown,
      selectable,
      evidence,
    });
  }
  return out;
}

/**
 * 서버가 날짜를 확정하지 못했어도, 형식이 올바른 날짜 후보가 하나뿐이면 그 값을 일정 날짜로 쓴다(지운 글씨 후보는 제외).
 * 따로 묻지 않고, 틀렸다면 사용자가 일정 화면에서 직접 고친다.
 */
function soleDateCandidate(e: VisitEvent): Candidate | null {
  const date = e.fields?.date;
  if (!date || formatDate(date.value)) return null;
  const valid = (date.candidates ?? []).filter((c) => c.mark !== 'crossed_out' && formatDate(c.value));
  return valid.length > 0 && valid.every((c) => c.value === valid[0].value) ? valid[0] : null;
}

/** 일정 카드에 이미 보여 주는 시작 시각과, 그 밖에 값이 비어 있는 시각은 따로 묻지 않는다. */
export function skippedTimeIndexes(e: VisitEvent): Set<number> {
  const times = e.times ?? [];
  const start = pickStartTime(times);
  const skipped = new Set<number>();
  if (!start) return skipped;
  times.forEach((t, index) => { if (t === start || !formatTime(t.start)) skipped.add(index); });
  return skipped;
}

function buildCandidateGroups(e: VisitEvent, byId: Map<string, LinkedEvidence>, docOf: DocumentOfPage): CandidateGroup[] {
  const groups: CandidateGroup[] = [];
  const skippedTimes = skippedTimeIndexes(e);
  // 사용자가 이미 확인하거나 고친 항목은 후보를 다시 묻지 않는다.
  const add = (id: string, label: string, pick: CandidatePick, list: Candidate[] | null | undefined, meta?: { status?: string; needs_review?: boolean } | null) => {
    if (meta?.status === 'user_confirmed' || meta?.status === 'extracted' && meta.needs_review === false) return;
    const candidates = toCandidateViews(list, pick, byId, docOf);
    if (candidates.length > 0) groups.push({ id, label, pick, candidates });
  };
  const fields = e.fields ?? {};
  if (!soleDateCandidate(e)) add('date', '날짜', { kind: 'date' }, fields.date?.candidates, fields.date);
  (e.times ?? []).forEach((t, index) => {
    if (skippedTimes.has(index)) return;
    add(`time:${index}`, TIME_KIND_LABEL[t.kind] ?? '시간', { kind: 'time', index }, t.candidates, t);
  });
  add('location', FIELD_LABEL.location, { kind: 'location' }, fields.location?.candidates, fields.location);
  add('department', FIELD_LABEL.department, { kind: 'detail', key: 'department' }, fields.department?.candidates, fields.department);
  add('exam_name', FIELD_LABEL.exam_name, { kind: 'detail', key: 'exam_name' }, fields.exam_name?.candidates, fields.exam_name);
  return groups;
}

function eventTitle(e: VisitEvent, examName: FieldView | undefined): string {
  if (examName?.text) return examName.text;
  return EVENT_KIND_LABEL[e.kind] ?? '일정';
}

/** 일정 시작 시각: 예약 → 접수 → 도착 → 그 밖의 순으로, 값이 올바른 첫 시각 */
function pickStartTime(times: VisitEvent['times']): VisitEvent['times'][number] | null {
  const valid = times.filter((t) => formatTime(t.start));
  for (const kind of START_PRIORITY) {
    const found = valid.find((t) => t.kind === kind);
    if (found) return found;
  }
  return valid[0] ?? null;
}

function toEventView(
  e: VisitEvent,
  instructions: Instruction[],
  byId: Map<string, LinkedEvidence>,
  title?: string,
  docOf: DocumentOfPage = () => null,
): EventView {
  const fields = e.fields ?? {};
  const examName = fields.exam_name ? toFieldView('exam_name', fields.exam_name, byId) : undefined;

  const dateField = fields.date;
  const sole = soleDateCandidate(e);
  const formatted = dateField ? formatDate(dateField.value) ?? (sole ? formatDate(sole.value) : null) : null;
  const dateValue = sole?.value ?? dateField?.value ?? null;
  const dateReview = sole ? toReview({ needs_review: false, review_reason: null })
    : formatted && dateField ? toReview(dateField, toEvidence(dateField.evidence_ids, byId).length > 0) : toReview({
    needs_review: true,
    review_reason: dateField?.review_reason || (dateField?.value ? 'invalid_format' : 'incomplete'),
  });

  const details: FieldView[] = [];
  for (const key of DETAIL_ORDER) {
    const f = fields[key];
    if (f) details.push(toFieldView(key, f, byId));
  }

  const skippedTimes = skippedTimeIndexes(e);
  // 공유·달력 안내가 불확실한 시각을 알 수 있도록 각 시각의 review는 그대로 둔다. 묻지 않는 것은 확인 개수와 확인 화면에서 뺀다.
  const times = (e.times ?? []).map((t) => toTimeView(t, byId));
  const start = pickStartTime(e.times ?? []);
  const linked = instructions
    .filter((i) => i.applies_to?.includes(e.event_id) && !needsInstructionLink(i))
    .map((i) => toInstructionView(i, byId));

  const reviewCount =
    (dateReview.needsReview ? 1 : 0) +
    (examName?.review.needsReview ? 1 : 0) +
    details.filter((d) => d.review.needsReview).length +
    times.filter((t, index) => t.review.needsReview && !skippedTimes.has(index)).length +
    linked.filter(needsInstructionAction).length;

  const view: EventView = {
    id: e.event_id,
    kindLabel: EVENT_KIND_LABEL[e.kind] ?? '일정',
    title: title ?? eventTitle(e, examName),
    dateKey: formatted ? dateValue : null,
    startTime: start?.start ?? null,
    endTime: start && formatTime(start.end) ? start.end : null,
    dateText: formatted?.dateText ?? null,
    yearText: formatted?.yearText ?? null,
    dateReview,
    dateEvidence: sole ? toEvidence(sole.evidence_ids ?? [], byId) : dateField ? toEvidence(dateField.evidence_ids, byId) : [],
    times,
    unaskedTimes: [...skippedTimes],
    details,
    examName: examName ?? null,
    instructions: linked,
    reviewCount,
    sharedReviewCount: 0,
    candidateGroups: buildCandidateGroups(e, byId, docOf),
  };
  view.displayGroupKey = bloodTestGroupKey(view);
  return view;
}

function toContactView(c: Contact, index: number, byId: Map<string, LinkedEvidence>, edits?: ContactEdits): ContactView {
  const key = JSON.stringify([index, c.label, c.value]);
  const value = edits?.[key];
  const confirmed = typeof value === 'string' && !!value.trim();
  return { key, label: c.label, value: confirmed ? value : c.value,
    review: confirmed ? toReview({ needs_review: false, review_reason: null }) : toReview(c, toEvidence(c.evidence_ids ?? [], byId).length > 0),
    evidence: toEvidence(c.evidence_ids ?? [], byId) };
}

/** 날짜 → 시각 순. 날짜가 없는 일정은 뒤로 보낸다. */
function sortKey(e: VisitEvent): string {
  const date = soleDateCandidate(e)?.value ?? e.fields?.date?.value ?? '9999-99-99';
  const time = pickStartTime(e.times ?? [])?.start ?? '99:99';
  return `${date} ${time}`;
}

/**
 * 접수·도착·기타 안내(예: QR 코드로 예약이 가능합니다)는 특정 검사 준비가 아니라 병원 이용 안내라서
 * 일정에 연결하라고 하지 않고 ‘참고 안내’로 보여 준다. 서버가 어느 일정을 지정했더라도, 일정이 둘 이상인데
 * 모든 일정에 똑같이 붙은 안내는 일정별 안내가 아니라 안내문 전반의 안내로 본다.
 * ‘검사 30분 전’처럼 시점이 있는 안내와 일부 일정에만 붙은 안내는 그 일정의 안내로 둔다.
 */
export function isHospitalGuide(i: Instruction, eventIds: ReadonlySet<string>, isReference = false): boolean {
  if (!['arrival', 'other'].includes(i.category) || i.timing || /\d\s*(?:분|시간|일)\s*전/.test(i.text)) return false;
  const targets = new Set((i.applies_to ?? []).filter(id => eventIds.has(id)));
  // ‘셔틀버스 이용 안내는 안내문 사진에서 볼 수 있어요’ 같은 참고 링크는 일정마다 그대로 보여 준다.
  return targets.size === 0 || (!isReference && eventIds.size >= 2 && targets.size === eventIds.size);
}

export function toPlanView(source: VisitPlan, edits?: DateEdits, contactEdits?: ContactEdits): PlanView {
  const plan = edits ? applyDateEdits(source, edits) : source;
  const byId = new Map(plan.evidence.map((e) => [e.id, { ...e, image: resolveEvidenceImage(plan, e.id) }]));
  const docOf = documentOfPage(plan.document.pages ?? []);

  const sorted = [...plan.events].sort((a, b) => sortKey(a).localeCompare(sortKey(b)));
  const eventIds = new Set(plan.events.map((e) => e.event_id));
  const hospitalGuide = (i: Instruction) => isHospitalGuide(i, eventIds, !!toInstructionView(i, byId).referenceTitle);
  // 병원 이용 안내는 일정별 안내에 넣지 않고 ‘참고 안내’로만 보여 준다.
  const events = withInstructionReviewCounts(sorted.map((e) => toEventView(e, plan.instructions.filter(i => !hospitalGuide(i)), byId,
    edits?.[editKey(plan.document_id, e.event_id)]?.title, docOf)));

  for (const event of events) {
    for (const item of event.instructions) {
      const raw = plan.instructions.find(i => i.instruction_id === item.id);
      item.originalTargetKeys = (raw?.applies_to ?? []).map(id => `d:${plan.document_id}:${id}`);
    }
  }

  const instructionView = (i: Instruction) => {
    const item = toInstructionView(i, byId);
    return hospitalGuide(i) ? { ...resolveInstructionLink(item), group: 'know' as const } : item;
  };
  // 연결 정보가 없거나, 연결된 일정이 모두 문서에 없는 안내도 빠뜨리지 않고 보여 준다.
  const unlinkedInstructions = plan.instructions
    .filter((i) => needsInstructionLink(i) || !i.applies_to || !i.applies_to.some((id) => eventIds.has(id)) || hospitalGuide(i))
    // 병원 전체 안내는 체크·준비 항목이 아니라 ‘참고 안내’로 보여 준다.
    .map(instructionView);

  const linkableIds = new Set(plan.instructions.filter(i => !hospitalGuide(i)).map(i => i.instruction_id));
  const linkableInstructions = plan.instructions.filter(i => linkableIds.has(i.instruction_id)).map(i => ({
    ...toInstructionView(i, byId),
    originalTargetKeys: needsInstructionLink(i) ? [] : (i.applies_to ?? [])
      .filter(id => eventIds.has(id)).map(id => `d:${plan.document_id}:${id}`),
  })).filter(i => !i.referenceTitle);

  const contacts = plan.contacts.map((c, index) => toContactView(c, index, byId, contactEdits));

  // 준비사항은 여러 일정에 연결될 수 있어 중복 집계하지 않는다.
  const eventItemCount = events.reduce(
    (sum, e) => sum + e.reviewCount + e.sharedReviewCount - e.instructions.filter(needsInstructionAction).length,
    0,
  );
  const instructionCount = plan.instructions.map(instructionView).filter(needsInstructionAction).length;
  const reviewCount =
    eventItemCount + instructionCount + contacts.filter((c) => c.review.needsReview).length;

  return {
    planId: plan.document_id,
    hospital: plan.document.hospital,
    title: plan.document.title ?? null,
    events,
    unlinkedInstructions,
    linkableInstructions,
    contacts,
    reviewCount,
    outOfScope: plan.document.doc_type === 'out_of_scope',
    mixed: plan.document.doc_type === 'mixed',
  };
}

/* ───────── 홈·캘린더·읽어 주기에서 쓰는 도우미 ───────── */

const MS_PER_DAY = 24 * 60 * 60 * 1000;

/** 오늘은 D-DAY, 지난 일정은 null. */
export function ddayText(dateKey: string | null, today: Date): string | null {
  if (!dateKey) return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateKey);
  if (!m) return null;
  const target = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  const base = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  const days = Math.round((target - base) / MS_PER_DAY);
  if (days < 0) return null;
  return days === 0 ? 'D-DAY' : `D-${days}`;
}

/** 오늘부터 남은 날 수. 지난 일정이나 날짜가 없으면 null */
export function daysUntil(dateKey: string | null, today: Date): number | null {
  if (!dateKey) return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateKey);
  if (!m) return null;
  const target = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  const base = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  const days = Math.round((target - base) / MS_PER_DAY);
  return days < 0 ? null : days;
}

export function distanceText(dateKey: string | null, today: Date): string | null {
  if (!dateKey) return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateKey);
  if (!m) return null;
  const target = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  const base = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate());
  const days = Math.round((target - base) / MS_PER_DAY);
  if (days < 0) return null;
  if (days === 0) return '오늘';
  if (days === 1) return '내일';
  if (days === 7) return '일주일 뒤';
  return `${days}일 뒤`;
}

/** 모든 준비사항을 한 번씩만 (여러 일정에 연결된 항목 중복 제거) */
export function allInstructions(view: PlanView): InstructionView[] {
  const seen = new Set<string>();
  const out: InstructionView[] = [];
  for (const e of view.events) {
    for (const i of e.instructions) {
      if (!seen.has(i.id)) {
        seen.add(i.id);
        out.push(i);
      }
    }
  }
  for (const i of view.unlinkedInstructions) {
    if (!seen.has(i.id)) {
      seen.add(i.id);
      out.push(i);
    }
  }
  return out;
}

export function linkedGuideInstructions(view: PlanView): InstructionView[] {
  return view.linkableInstructions.filter(i => !i.notApplicable).map(resolveInstructionLink);
}
