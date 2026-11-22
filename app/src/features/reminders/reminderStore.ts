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
}

const FILE = 'reminders';
let state: State = { entries: {} };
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

async function hydrate() {
  const raw = await readStored(FILE);
  if (!raw) return;
  try {
    const parsed = JSON.parse(raw) as State;
    const entries: Record<string, Entry> = {};
    for (const [key, value] of Object.entries(parsed.entries ?? {})) {
      if (value && Array.isArray(value.offsets) && Array.isArray(value.ids)) entries[key] = value;
    }
    state = { entries: { ...entries, ...state.entries } };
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

/**
 * 이 일정의 알림을 offsets대로 다시 예약한다. (이전에 예약한 알림은 모두 취소)
 * 이미 지난 시각의 알림은 만들지 않고 skipped로 센다. offsets가 비어 있으면 알림을 모두 끈다.
 */
export async function applyReminders(
  key: string,
  draft: PhoneEventDraft,
  needsReview: boolean,
  offsets: OffsetId[],
  route: string,
): Promise<ApplyResult> {
  if (!notificationsSupported) return { status: 'unsupported' };
  await ready;

  try {
    if (offsets.length > 0) {
      if (!(await ensurePermission())) return { status: 'denied' };
      await ensureChannel();
    }

    // 먼저 예약한 알림을 지운다.
    for (const id of (state.entries[key] ?? EMPTY).ids) await cancelReminder(id);

    const { planned, skipped } = planReminders(draft, offsets, new Date(), needsReview);
    const ids: string[] = [];
    const done: OffsetId[] = [];
    for (const p of planned) {
      ids.push(await scheduleReminder(p, route));
      done.push(p.offsetId);
    }

    const entries = { ...state.entries };
    if (done.length > 0) entries[key] = { offsets: done, ids };
    else delete entries[key];
    set({ entries });
    return { status: 'ok', scheduled: done.length, skipped: skipped.length };
  } catch {
    return { status: 'error' };
  }
}

/** 일정을 지울 때 그 일정의 알림도 함께 지운다. */
export async function clearReminders(key: string): Promise<void> {
  await ready;
  const entry = state.entries[key];
  if (!entry) return;
  for (const id of entry.ids) await cancelReminder(id);
  const entries = { ...state.entries };
  delete entries[key];
  set({ entries });
}

/** 안내문 결과를 내 일정에서 뺄 때 그 결과의 모든 일정 알림을 지운다. */
export async function clearRemindersByPrefix(prefix: string): Promise<void> {
  await ready;
  for (const key of Object.keys(state.entries)) {
    if (key.startsWith(prefix)) await clearReminders(key);
  }
}
