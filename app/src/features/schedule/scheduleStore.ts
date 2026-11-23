import { useSyncExternalStore } from 'react';

import { clearChecklist } from '../checklist/checklistStore';
import { forgetPlan } from '../plan/planStore';
import { clearReminders, clearRemindersByPrefix, rescheduleReminders, type ApplyResult } from '../reminders/reminderStore';
import { readStored, writeStored } from './storage';
import { draftFromManual } from '../calendar/phoneEventDraft';
import { replaceManual, type ManualSchedule, type ManualScheduleInput } from './manualSchedule';
export type { ManualSchedule } from './manualSchedule';

/**
 * 내 일정 목록.
 * - planIds: 안내문으로 만든 결과(plan)의 ID. 일정 내용은 각 결과에서 읽어 온다.
 * - manual: 직접 입력한 일정. 이 앱에만 저장된다.
 */
export interface ScheduleState {
  /** 저장된 일정을 모두 불러왔는지 */
  hydrated: boolean;
  planIds: readonly string[];
  manual: readonly ManualSchedule[];
}

let state: ScheduleState = { hydrated: false, planIds: [], manual: [] };
const listeners = new Set<() => void>();
let persistence = Promise.resolve();

function set(next: ScheduleState) {
  state = next;
  listeners.forEach((l) => l());
  if (next.hydrated) {
    const saved = JSON.stringify({ planIds: next.planIds, manual: next.manual });
    persistence = persistence.then(() => writeStored(saved));
  }
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function isManual(value: unknown): value is ManualSchedule {
  const v = value as Partial<ManualSchedule> | null;
  return (
    !!v &&
    typeof v.id === 'string' &&
    typeof v.dateKey === 'string' &&
    typeof v.title === 'string' &&
    (v.time === null || typeof v.time === 'string')
  );
}

async function hydrate() {
  const raw = await readStored();
  let planIds: string[] = [];
  let manual: ManualSchedule[] = [];
  if (raw) {
    try {
      const parsed = JSON.parse(raw) as { planIds?: unknown; manual?: unknown };
      if (Array.isArray(parsed.planIds)) planIds = parsed.planIds.filter((x): x is string => typeof x === 'string');
      if (Array.isArray(parsed.manual)) manual = parsed.manual.filter(isManual);
    } catch {
      // 저장된 내용이 깨져 있으면 비어 있는 것으로 시작한다.
    }
  }
  // 불러오는 동안 추가된 일정이 있으면 함께 보존한다.
  set({
    hydrated: true,
    planIds: [...new Set([...planIds, ...state.planIds])],
    manual: [...manual, ...state.manual.filter((m) => !manual.some((x) => x.id === m.id))],
  });
}

/** 앱이 시작될 때(이 파일을 처음 불러올 때) 저장된 일정을 한 번 읽어 온다. */
const ready = hydrate();

/** 저장된 일정을 모두 읽은 뒤에 바꾼다. (읽기 전에 바꾸면 저장 내용을 덮어쓸 수 있어서) */
function change(update: (current: ScheduleState) => ScheduleState) {
  void ready.then(() => set(update(state)));
}

export function useScheduleStore(): ScheduleState {
  return useSyncExternalStore(subscribe, () => state, () => state);
}

/** 안내문 결과를 내 일정에 넣는다. 이미 있으면 아무 일도 하지 않는다. */
export function addPlan(planId: string) {
  change((cur) => (cur.planIds.includes(planId) ? cur : { ...cur, planIds: [...cur.planIds, planId] }));
}

export function removePlan(planId: string) {
  void clearRemindersByPrefix(`d:${planId}:`);
  void forgetPlan(planId);
  clearChecklist(planId);
  change((cur) => ({ ...cur, planIds: cur.planIds.filter((id) => id !== planId) }));
}

export function addManual(input: Omit<ManualSchedule, 'id'>): string {
  const id = `m_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  change((cur) => ({ ...cur, manual: [...cur.manual, { ...input, id }] }));
  return id;
}

export function removeManual(id: string) {
  void clearReminders(`m:${id}`);
  change((cur) => ({ ...cur, manual: cur.manual.filter((m) => m.id !== id) }));
}

export async function updateManual(id: string, input: ManualScheduleInput): Promise<ApplyResult> {
  await ready;
  const manual = replaceManual(state.manual, id, input);
  const updated = manual.find(item => item.id === id)!;
  set({ ...state, manual });
  await persistence;
  const result = draftFromManual(updated);
  return rescheduleReminders(`m:${id}`, result.ok ? result.draft : null, false, `/schedule/${id}`);
}
