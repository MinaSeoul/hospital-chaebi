import { useSyncExternalStore } from 'react';

import { getPlan } from '../../api/plans';
import { mockPlans } from '../../mocks';
import type { VisitPlan } from '../../types/visitPlan';
import { clearReminders } from '../reminders/reminderStore';
import { readStored, writeStored } from '../schedule/storage';
import { editKey, type ConfirmedDate, type DateEdits } from './planEdits';

/**
 * 안내문 결과를 기기에 보관한다.
 *
 * 서버는 결과를 7일 뒤 지우고 DB도 없다. 그래서 결과를 처음 받을 때 기기에 복사해 두면,
 * 서버에서 지워진 뒤에도 일정이 남고 인터넷이 없어도 열린다. (앱 SQLite 저장이 생기면 이 파일의 저장 부분만 교체)
 *
 * - plans: 결과 ID → 서버가 준 결과 그대로
 * - edits: 사용자가 직접 확인한 날짜 (서버 결과는 바꾸지 않고 따로 둔다)
 * 시연용 목 데이터는 앱에 들어 있으니 보관하지 않는다.
 */
interface State {
  plans: Readonly<Record<string, VisitPlan>>;
  edits: DateEdits;
}

const FILE = 'plans';
let state: State = { plans: {}, edits: {} };
const listeners = new Set<() => void>();

function set(next: State) {
  state = next;
  listeners.forEach((l) => l());
  void writeStored(JSON.stringify(next), FILE);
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
    const parsed = JSON.parse(raw) as { plans?: Record<string, unknown>; edits?: Record<string, unknown> };
    const plans: Record<string, VisitPlan> = {};
    for (const [id, value] of Object.entries(parsed.plans ?? {})) if (isPlan(value)) plans[id] = value;
    const edits: Record<string, ConfirmedDate> = {};
    for (const [key, value] of Object.entries(parsed.edits ?? {})) {
      const v = value as Partial<ConfirmedDate> | null;
      if (v && typeof v.dateKey === 'string') edits[key] = { dateKey: v.dateKey };
    }
    // 읽는 동안 새로 생긴 항목이 있으면 함께 보존한다.
    state = { plans: { ...plans, ...state.plans }, edits: { ...edits, ...state.edits } };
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
  if (stored) return stored;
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
  set({ plans, edits });
}

/** 사용자가 확인한 날짜를 저장한다. 날짜가 바뀌면 이미 설정한 알림은 틀려지므로 함께 끈다. */
export async function confirmDate(planId: string, eventId: string, dateKey: string): Promise<void> {
  await ready;
  set({ ...state, edits: { ...state.edits, [editKey(planId, eventId)]: { dateKey } } });
  await clearReminders(`d:${planId}:${eventId}`);
}

/** 사용자가 직접 확인한 날짜 목록 (바뀌면 화면이 다시 그려진다) */
export function useDateEdits(): DateEdits {
  return useSyncExternalStore(subscribe, () => state.edits, () => state.edits);
}
