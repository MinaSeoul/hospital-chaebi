import { useSyncExternalStore } from 'react';

import { getPlan } from '../../api/plans';
import { mockPlans } from '../../mocks';
import type { VisitPlan } from '../../types/visitPlan';
import { rescheduleReminders, type ApplyResult } from '../reminders/reminderStore';
import { draftFromEvent } from '../calendar/phoneEventDraft';
import { toPlanView, type ContactEdits } from './viewModel';
import { readStored, writeStored } from '../schedule/storage';
import { syncGuidePhotoRetention } from '../archive/guidePhotos';
import { canEditInstructionText, editKey, instructionEditKey, mergeEventEdit, validateEventEdit, type EventEdit, type DateEdits } from './planEdits';

/**
 * 안내문 결과를 기기에 보관한다.
 *
 * 서버 결과의 조회 만료와 실제 삭제 정책은 별도다. 결과를 처음 받을 때 기기에 복사해 두면,
 * 서버에서 조회할 수 없게 된 뒤에도 일정이 남고 인터넷이 없어도 열린다.
 *
 * - plans: 결과 ID → 서버가 준 결과 그대로
 * - edits: 사용자가 수정한 날짜·시간·장소 (서버 결과와 별도 보관)
 * 시연용 목 데이터는 앱에 들어 있으니 보관하지 않는다.
 */
interface State {
  plans: Readonly<Record<string, VisitPlan>>;
  edits: DateEdits;
  contactEdits: Record<string, ContactEdits>;
}

const FILE = 'plans';
let state: State = { plans: {}, edits: {}, contactEdits: {} };
const listeners = new Set<() => void>();
let persistence = Promise.resolve();

function set(next: State) {
  state = next;
  listeners.forEach((l) => l());
  const saved = JSON.stringify(next);
  persistence = persistence.then(() => writeStored(saved, FILE));
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function isPlan(value: unknown): value is VisitPlan {
  const v = value as Partial<VisitPlan> | null;
  return !!v && typeof v.document_id === 'string' && Array.isArray(v.events) && Array.isArray(v.instructions);
}

async function hydrate() {
  const raw = await readStored(FILE);
  if (!raw) return;
  try {
    const parsed = JSON.parse(raw) as { plans?: Record<string, unknown>; contactEdits?: Record<string, ContactEdits>; edits?: Record<string, unknown> };
    const plans: Record<string, VisitPlan> = {};
    for (const [id, value] of Object.entries(parsed.plans ?? {})) if (isPlan(value)) plans[id] = value;
    const edits: Record<string, EventEdit> = {};
    for (const [key, value] of Object.entries(parsed.edits ?? {})) {
      if (!value || typeof value !== 'object') continue;
      try {
        const edit = value as EventEdit;
        validateEventEdit(edit);
        edits[key] = edit;
      } catch { /* 손상된 수정 항목만 제외한다. */ }
    }
    // 읽는 동안 새로 생긴 항목이 있으면 함께 보존한다.
    state = { contactEdits: { ...parsed.contactEdits, ...state.contactEdits }, plans: { ...plans, ...state.plans }, edits: { ...edits, ...state.edits } };
    listeners.forEach((l) => l());
  } catch {
    // 저장된 내용이 깨져 있으면 비어 있는 것으로 시작한다.
  }
}

/** 앱이 시작될 때(이 파일을 처음 불러올 때) 저장된 결과를 한 번 읽어 온다. */
const ready = hydrate();

/** 결과를 기기에 보관한다. 이미 있으면 그대로 둔다. */
export async function rememberPlan(plan: VisitPlan): Promise<void> {
  await ready;
  await syncGuidePhotoRetention(plan);
  if (mockPlans[plan.document_id] || state.plans[plan.document_id]) return;
  set({ ...state, plans: { ...state.plans, [plan.document_id]: plan } });
}

/**
 * 결과를 불러온다. 기기에 보관된 것이 있으면 서버를 부르지 않고 그것을 쓰고,
 * 없으면 서버에서 받아 와서 보관한 뒤 돌려준다.
 */
export async function loadPlan(planId: string): Promise<VisitPlan> {
  await ready;
  const stored = state.plans[planId];
  if (stored) {
    await syncGuidePhotoRetention(stored);
    return stored;
  }
  const plan = await getPlan(planId);
  await rememberPlan(plan);
  return plan;
}

/** 내 일정에서 뺄 때: 보관한 결과와 직접 확인한 값을 함께 지운다. */
export async function forgetPlan(planId: string): Promise<void> {
  await ready;
  const plans = { ...state.plans };
  delete plans[planId];
  const edits = Object.fromEntries(Object.entries(state.edits).filter(([key]) => !key.startsWith(`${planId}:`)));
  const contactEdits = { ...state.contactEdits };
  delete contactEdits[planId];
  set({ plans, edits, contactEdits });
}

/** 설정의 ‘내 정보 지우기’: 보관한 결과와 직접 확인한 값을 모두 지운다. */
export async function forgetAllPlans(): Promise<void> {
  await ready;
  set({ plans: {}, edits: {}, contactEdits: {} });
}

export async function updateEvent(planId: string, eventId: string, patch: EventEdit): Promise<ApplyResult> {
  await ready;
  const plan = await loadPlan(planId);
  const source = plan.events.find(event => event.event_id === eventId);
  if (!source) throw new Error('이 일정을 찾을 수 없어요.');
  validateEventEdit(patch, source);
  for (const id of Object.keys(patch.instructionTexts ?? {})) {
    const instruction = plan.instructions.find(item => item.instruction_id === id);
    if (!instruction) throw new Error('이 안내를 찾을 수 없어요.');
    if (!canEditInstructionText(instruction.category)) throw new Error('금식·약 안내는 앱에서 바꿀 수 없어요. 병원에 확인해 주세요.');
  }
  const key = editKey(planId, eventId);
  const edit = mergeEventEdit(state.edits[key], patch);
  const edits = { ...state.edits, [key]: edit };
  set({ ...state, edits });
  await persistence;
  const view = toPlanView(plan, edits, state.contactEdits[planId]);
  const event = view.events.find(item => item.id === eventId)!;
  const result = draftFromEvent(event, view.hospital, view.contacts);
  return rescheduleReminders(`d:${planId}:${eventId}`, result.ok ? result.draft : null,
    result.ok && result.needsReview, `/result/${planId}/event/${eventId}`);
}

export function confirmDate(planId: string, eventId: string, dateKey: string): Promise<ApplyResult> {
  return updateEvent(planId, eventId, { dateKey });
}

export async function confirmInstruction(planId: string, instructionId: string): Promise<void> {
  const plan = await loadPlan(planId);
  if (!plan.instructions.some(item => item.instruction_id === instructionId)) throw new Error('이 안내를 찾을 수 없어요.');
  const key = instructionEditKey(planId);
  set({ ...state, edits: { ...state.edits, [key]: mergeEventEdit(state.edits[key], {
    confirmed: [`instruction:${instructionId}`],
  }) } });
  await persistence;
}

/** 사용자 수정값 구독. 기존 날짜 확인 저장 형식도 지원한다. */
export function useContactEdits(planId?: string) {
  const snapshot = () => planId ? state.contactEdits[planId] : undefined;
  return useSyncExternalStore(subscribe, snapshot, snapshot);
}

export async function saveContactValue(planId: string, key: string, value: string) {
  await ready;
  if (!value.trim()) throw new Error('문의처를 입력해 주세요.');
  set({ ...state, contactEdits: { ...state.contactEdits,
    [planId]: { ...state.contactEdits[planId], [key]: value.trim() } } });
  await persistence;
}

export function useDateEdits(): DateEdits {
  return useSyncExternalStore(subscribe, () => state.edits, () => state.edits);
}
