import { useSyncExternalStore } from 'react';

import { clearChecklist } from '../checklist/checklistStore';
import { forgetAllPlans, forgetPlan } from '../plan/planStore';
import { clearReminders, clearRemindersByPrefix, rescheduleReminders, type ApplyResult } from '../reminders/reminderStore';
import { withoutDocumentEvent } from './removeDocumentEvent';
import { readStored, writeStored } from './storage';
import { removeGuidePhotos } from '../archive/guidePhotos';
import { forgetPreparationLinks } from '../plan/preparationLinkStore';
import { draftFromManual } from '../calendar/phoneEventDraft';
import { normalizeManual, replaceManual, type ManualSchedule, type ManualScheduleInput } from './manualSchedule';
export type { ManualSchedule } from './manualSchedule';

/**
 * 내 일정 목록.
 * - planIds: 안내문으로 만든 결과(plan)의 ID. 일정 내용은 각 결과에서 읽어 온다.
 * - manual: 직접 입력한 일정. 이 앱에만 저장된다.
 */
export interface MergedEvent {
  planId: string;
  eventId: string;
  targetKey: string;
}

export interface ScheduleState {
  /** 저장된 일정을 모두 불러왔는지 */
  hydrated: boolean;
  planIds: readonly string[];
  archiveIds: readonly string[];
  hiddenGuideIds?: readonly string[];
  mergedEvents: MergedEvent[];
  selections: Record<string, string[]>;
  guideLinks: Record<string, string>;
  manual: readonly ManualSchedule[];
}

let state: ScheduleState = { hydrated: false, planIds: [], archiveIds: [], mergedEvents: [], selections: {}, guideLinks: {}, manual: [] };
const listeners = new Set<() => void>();
let persistence = Promise.resolve();

function set(next: ScheduleState) {
  if (next === state) return;
  state = next;
  listeners.forEach((l) => l());
  if (next.hydrated) {
    const saved = JSON.stringify(next);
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
    (v.hospital == null || typeof v.hospital === 'string') &&
    (v.time === null || typeof v.time === 'string')
  );
}

async function hydrate() {
  const raw = await readStored();
  let planIds: string[] = [];
  let mergedEvents: MergedEvent[] = [];
  let archiveIds: string[] = [];
  let hiddenGuideIds: string[] = [];
  let selections: Record<string, string[]> = {};
  let guideLinks: Record<string, string> = {};
  let manual: ManualSchedule[] = [];
  if (raw) {
    try {
      const parsed = JSON.parse(raw) as { hiddenGuideIds?: unknown; mergedEvents?: MergedEvent[]; planIds?: unknown; manual?: unknown; archiveIds?: unknown; selections?: Record<string, string[]>; guideLinks?: Record<string, string> };
      if (Array.isArray(parsed.hiddenGuideIds)) hiddenGuideIds = parsed.hiddenGuideIds.filter((x): x is string => typeof x === 'string');
      if (Array.isArray(parsed.planIds)) planIds = parsed.planIds.filter((x): x is string => typeof x === 'string');
      if (Array.isArray(parsed.mergedEvents)) mergedEvents = parsed.mergedEvents.filter(m =>
        m && typeof m.planId === 'string' && typeof m.eventId === 'string' && typeof m.targetKey === 'string');
      archiveIds = Array.isArray(parsed.archiveIds) ? parsed.archiveIds.filter((x): x is string => typeof x === 'string') : planIds;
      selections = Object.fromEntries(Object.entries(parsed.selections ?? {}).filter(([, ids]) => Array.isArray(ids) && ids.every(id => typeof id === 'string')));
      guideLinks = Object.fromEntries(Object.entries(parsed.guideLinks ?? {}).filter(([, key]) => typeof key === 'string'));
      if (Array.isArray(parsed.manual)) manual = parsed.manual.filter(isManual);
    } catch {
      // 저장된 내용이 깨져 있으면 비어 있는 것으로 시작한다.
    }
  }
  // 불러오는 동안 추가된 일정이 있으면 함께 보존한다.
  set({
    hydrated: true, mergedEvents, archiveIds, hiddenGuideIds, selections, guideLinks,
    planIds: [...new Set([...planIds, ...state.planIds])],
    manual: [...manual, ...state.manual.filter((m) => !manual.some((x) => x.id === m.id))],
  });
}

/** 앱이 시작될 때(이 파일을 처음 불러올 때) 저장된 일정을 한 번 읽어 온다. */
const ready = hydrate();

/** 저장된 일정을 모두 읽은 뒤에 바꾼다. (읽기 전에 바꾸면 저장 내용을 덮어쓸 수 있어서) */
function change(update: (current: ScheduleState) => ScheduleState) {
  if (state.hydrated) set(update(state));
  else void ready.then(() => set(update(state)));
}

export function useScheduleStore(): ScheduleState {
  return useSyncExternalStore(subscribe, () => state, () => state);
}

/** 안내문 결과를 내 일정에 넣는다. 이미 있으면 아무 일도 하지 않는다. */
export function archivePlan(planId: string) {
  change(cur => cur.archiveIds.includes(planId) ? cur : { ...cur, archiveIds: [...cur.archiveIds, planId] });
}

export function linkGuide(planId: string, scheduleKey: string | null) {
  change(cur => {
    const guideLinks = { ...cur.guideLinks };
    if (scheduleKey) guideLinks[planId] = scheduleKey;
    else delete guideLinks[planId];
    return { ...cur, guideLinks };
  });
}

export function savePlanSelection(planId: string, eventIds: string[], merges: MergedEvent[] = []) {
  change(cur => ({ ...cur, mergedEvents: [...cur.mergedEvents.filter(m => m.planId !== planId), ...merges], selections: { ...cur.selections, [planId]: eventIds },
    planIds: [...new Set([...cur.planIds, planId])], archiveIds: [...new Set([...cur.archiveIds, planId])] }));
}

export function addPlan(planId: string) {
  archivePlan(planId);
  change((cur) => (cur.planIds.includes(planId) ? cur : { ...cur, planIds: [...cur.planIds, planId] }));
}

export function removePlan(planId: string) {
  void forgetPreparationLinks(planId);
  removeGuidePhotos(planId);
  void clearRemindersByPrefix(`d:${planId}:`);
  void forgetPlan(planId);
  clearChecklist(planId);
  change(cur => {
    const selections = { ...cur.selections };
    delete selections[planId];
    const guideLinks = Object.fromEntries(Object.entries(cur.guideLinks)
      .filter(([id, key]) => id !== planId && !key.startsWith(`d:${planId}:`)));
    return { ...cur, selections, guideLinks, mergedEvents: cur.mergedEvents.filter(m => m.planId !== planId && !m.targetKey.startsWith(`d:${planId}:`)),
      archiveIds: cur.archiveIds.filter(id => id !== planId), planIds: cur.planIds.filter(id => id !== planId) };
  });
}

export function addManual(input: Omit<ManualSchedule, 'id'>, guideId?: string): string {
  const id = `m_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  const normalized = normalizeManual(input);
  change(cur => ({ ...cur, manual: [...cur.manual, { ...normalized, id }],
    guideLinks: guideId ? { ...cur.guideLinks, [guideId]: `m:${id}` } : cur.guideLinks }));
  return id;
}

export async function removeDocumentEvent(planId: string, eventId: string, allEventIds: string[]) {
  if (!(await clearReminders(`d:${planId}:${eventId}`))) return false;
  await ready;
  set(withoutDocumentEvent(state, planId, eventId, allEventIds));
  await persistence;
  return true;
}

export async function removeManual(id: string) {
  if (!(await clearReminders(`m:${id}`))) return false;
  await ready;
  change((cur) => ({ ...cur, guideLinks: Object.fromEntries(Object.entries(cur.guideLinks).filter(([, key]) => key !== `m:${id}`)), manual: cur.manual.filter((m) => m.id !== id) }));
  await persistence;
  return true;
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

/**
 * 설정의 ‘내 정보 지우기’. 이 휴대폰에 저장된 일정·안내문 결과·준비사항 체크·알림·안내문 사진을 모두 지운다.
 * 서버에 올라간 결과는 여기서 지울 수 없다. 알림을 취소하지 못하면 false를 돌려주고 멈춘다.
 */
export async function clearAllLocalData(): Promise<boolean> {
  await ready;
  const planIds = new Set([...state.planIds, ...state.archiveIds, ...Object.keys(state.selections), ...Object.keys(state.guideLinks)]);
  for (const id of planIds) removePlan(id);
  for (const item of [...state.manual]) if (!(await removeManual(item.id))) return false;
  try { await clearRemindersByPrefix(''); } catch { return false; }
  await forgetAllPlans();
  set({ ...state, planIds: [], archiveIds: [], hiddenGuideIds: [], mergedEvents: [], selections: {}, guideLinks: {}, manual: [] });
  await persistence;
  return true;
}
