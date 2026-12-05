import { useSyncExternalStore } from 'react';

import type { PhoneEventDraft } from '../calendar/phoneEventDraft';
import { readStored, writeStored } from '../schedule/storage';
import {
  cancelReminder,
  ensureChannel,
  ensurePermission,
  notificationsSupported,
  scheduleReminder,
} from './notifications';
import { planReminders, type OffsetId } from './reminderPlan';
import { reminderSignature, reminderWanted, type SyncTarget } from './reminderSyncRules';
import { replaceNotificationIds } from './reminderReplacement';

/**
 * 일정별 알림 설정.
 * 어떤 시점(offsets)으로 알림을 예약했는지와, 취소할 때 쓸 알림 번호(ids)를 기기에 저장한다.
 * 키는 일정 키다: 안내문 일정 "d:<결과 id>:<일정 id>", 직접 입력 일정 "m:<일정 id>"
 */
interface Entry {
  offsets: OffsetId[];
  ids: string[];
}
interface State {
  entries: Readonly<Record<string, Entry>>;
  /** 사용자가 알림을 끈 일정 키 */
  muted: readonly string[];
  /** 설정 탭의 알림 시점에 맞춰 이미 알림을 만든 일정: 키 → 만들 때의 표식(reminderSignature) */
  synced: Readonly<Record<string, string>>;
}

const FILE = 'reminders';
let state: State = { entries: {}, muted: [], synced: {} };
const listeners = new Set<() => void>();
let persistence = Promise.resolve();
const pending = new Map<string, Promise<unknown>>();

function enqueue<T>(key: string, action: () => Promise<T>): Promise<T> {
  const previous = pending.get(key) ?? Promise.resolve();
  const task = previous.catch(() => undefined).then(action);
  pending.set(key, task);
  void task.finally(() => { if (pending.get(key) === task) pending.delete(key); }).catch(() => undefined);
  return task;
}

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

async function hydrate() {
  const raw = await readStored(FILE);
  if (!raw) return;
  try {
    const parsed = JSON.parse(raw) as State;
    const entries: Record<string, Entry> = {};
    for (const [key, value] of Object.entries(parsed.entries ?? {})) {
      if (value && Array.isArray(value.offsets) && Array.isArray(value.ids)) entries[key] = value;
    }
    const muted = Array.isArray(parsed.muted) ? parsed.muted.filter((key): key is string => typeof key === 'string') : [];
    const synced = Object.fromEntries(Object.entries(parsed.synced ?? {}).filter(([, sig]) => typeof sig === 'string'));
    state = { entries: { ...entries, ...state.entries }, muted: [...new Set([...muted, ...state.muted])], synced: { ...synced, ...state.synced } };
    listeners.forEach((l) => l());
  } catch {
    // 저장된 내용이 깨져 있으면 비어 있는 것으로 시작한다.
  }
}

/** 저장된 설정을 모두 읽은 뒤에 바꾼다. */
const ready = hydrate();

const EMPTY: Entry = { offsets: [], ids: [] };

/** 이 일정에 설정된 알림 시점 목록 */
export function useReminderOffsets(key: string): readonly OffsetId[] {
  return useSyncExternalStore(
    subscribe,
    () => (state.entries[key] ?? EMPTY).offsets,
    () => EMPTY.offsets,
  );
}

export type ApplyResult =
  | { status: 'ok'; scheduled: number; skipped: number }
  /** 알림 권한이 꺼져 있다 */
  | { status: 'denied' }
  | { status: 'unsupported' }
  | { status: 'error' };

async function replaceReminders(
  key: string, draft: PhoneEventDraft, needsReview: boolean, offsets: OffsetId[], route: string,
): Promise<ApplyResult> {
  if (!notificationsSupported) return { status: 'unsupported' };
  await ready;
  try {
    if (offsets.length > 0) {
      if (!(await ensurePermission())) return { status: 'denied' };
      await ensureChannel();
    }
    const { planned, skipped } = planReminders(draft, offsets, new Date(), needsReview);
    const ids = await replaceNotificationIds(
      (state.entries[key] ?? EMPTY).ids, planned,
      id => cancelReminder(id, true), reminder => scheduleReminder(reminder, route),
      () => {
        const entries = { ...state.entries };
        delete entries[key];
        set({ ...state, entries });
      },
    );
    if (ids.length) set({ ...state, entries: { ...state.entries, [key]: { ids, offsets: planned.map(p => p.offsetId) } } });
    return { status: 'ok', scheduled: ids.length, skipped: skipped.length };
  } catch {
    return { status: 'error' };
  }
}

function without<T>(record: Readonly<Record<string, T>>, key: string): Record<string, T> {
  const next = { ...record };
  delete next[key];
  return next;
}

async function clearEntry(key: string): Promise<boolean> {
  await ready;
  const entry = state.entries[key];
  if (!entry) {
    if (state.synced[key] !== undefined) set({ ...state, synced: without(state.synced, key) });
    return true;
  }
  try {
    for (const id of entry.ids) await cancelReminder(id, true);
    set({ ...state, entries: without(state.entries, key), synced: without(state.synced, key) });
    return true;
  } catch {
    return false;
  }
}

export function clearReminders(key: string): Promise<boolean> {
  return enqueue(key, () => clearEntry(key));
}

export function rescheduleReminders(
  key: string, draft: PhoneEventDraft | null, needsReview: boolean, route: string,
): Promise<ApplyResult> {
  return enqueue(key, async () => {
    await ready;
    const offsets = [...(state.entries[key] ?? EMPTY).offsets];
    if (!(await clearEntry(key))) return { status: 'error' };
    if (!draft || offsets.length === 0) return { status: 'ok', scheduled: 0, skipped: offsets.length };
    return replaceReminders(key, draft, needsReview, offsets, route);
  });
}

export async function clearRemindersByPrefix(prefix: string): Promise<void> {
  await ready;
  for (const key of Object.keys(state.entries)) {
    if (key.startsWith(prefix)) await clearReminders(key);
  }
  // 모두 지울 때는 끈 일정 기록도 함께 지운다.
  if (prefix === '') set({ ...state, muted: [], synced: {} });
}

/** 이 일정의 알림을 사용자가 껐는지 */
export function useReminderMuted(key: string): boolean {
  return useSyncExternalStore(subscribe, () => state.muted.includes(key), () => false);
}

/** 알림을 끈 일정 키 목록. 목록이 바뀌면 자동 맞춤을 다시 돌리는 데 쓴다. */
export function useMutedReminderKeys(): readonly string[] {
  return useSyncExternalStore(subscribe, () => state.muted, () => state.muted);
}

/**
 * 한 일정의 알림을 설정 탭에서 정한 시점(offsets)에 맞춘다.
 * 만들 필요가 없거나 이미 맞춰져 있으면 null, 만들었으면 그 결과를 돌려준다. 권한이 없으면 표식을 남기지 않아 나중에 다시 시도한다.
 */
async function syncOne(target: SyncTarget, offsets: OffsetId[]): Promise<ApplyResult | null> {
  await ready;
  const { key, result, route } = target;
  if (!reminderWanted(result, state.muted.includes(key), offsets)) {
    if (state.entries[key] || state.synced[key] !== undefined) await clearEntry(key);
    return null;
  }
  const signature = reminderSignature(result.draft, offsets);
  if (state.synced[key] === signature) return null;
  const applied = await replaceReminders(key, result.draft, false, offsets, route);
  if (applied.status === 'ok') set({ ...state, synced: { ...state.synced, [key]: signature } });
  return applied;
}

/** 저장된 모든 일정의 알림을 설정 탭의 알림 시점에 맞춘다. 사라진 일정의 알림은 건드리지 않는다. */
export async function syncReminders(targets: readonly SyncTarget[], offsets: OffsetId[]): Promise<void> {
  for (const target of targets) {
    await enqueue(target.key, () => syncOne(target, offsets)).catch(() => undefined);
  }
}

/** 일정 상세의 스위치를 끈다: 이 일정의 알림을 없애고 앞으로도 만들지 않는다. */
export function turnOffReminder(key: string): Promise<void> {
  return enqueue(key, async () => {
    await ready;
    if (!state.muted.includes(key)) set({ ...state, muted: [...state.muted, key] });
    await clearEntry(key);
  });
}

/** 일정 상세의 스위치를 켠다: 설정 탭의 알림 시점으로 바로 만든다. */
export function turnOnReminder(target: SyncTarget, offsets: OffsetId[]): Promise<ApplyResult | null> {
  return enqueue(target.key, async () => {
    await ready;
    set({ ...state, muted: state.muted.filter(key => key !== target.key), synced: without(state.synced, target.key) });
    return syncOne(target, offsets);
  });
}
