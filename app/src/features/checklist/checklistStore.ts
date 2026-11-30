import { useCallback, useSyncExternalStore } from 'react';

import { readStored, writeStored } from '../schedule/storage';
import { changeChecklist, checklistDone, checklistKey } from './checklistScope';

/**
 * 준비사항 체크리스트 완료 상태.
 *
 * 기기에 저장해 앱을 다시 켜도 유지된다. (웹: localStorage / 앱: 문서 폴더 JSON)
 * 앱 SQLite 저장이 구현되면 이 파일의 저장 부분만 교체한다.
 * 화면은 useChecklist()만 사용한다.
 */
type DoneSet = ReadonlySet<string>;

const FILE = 'checklist';
const EMPTY: DoneSet = new Set();
const doneByPlan = new Map<string, DoneSet>();
const listeners = new Set<() => void>();
let persistence = Promise.resolve();

function emit() {
  listeners.forEach((l) => l());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function save() {
  const data: Record<string, string[]> = {};
  doneByPlan.forEach((set, planId) => {
    if (set.size > 0) data[planId] = [...set];
  });
  const saved = JSON.stringify(data);
  persistence = persistence.catch(() => undefined).then(() => writeStored(saved, FILE));
}

async function hydrate() {
  const raw = await readStored(FILE);
  if (!raw) return;
  try {
    const data = JSON.parse(raw) as Record<string, unknown>;
    for (const [planId, ids] of Object.entries(data)) {
      if (!Array.isArray(ids)) continue;
      // 읽는 동안 이미 눌러 둔 항목은 함께 보존한다.
      const merged = new Set<string>(doneByPlan.get(planId) ?? []);
      ids.forEach((id) => typeof id === 'string' && merged.add(id));
      doneByPlan.set(planId, merged);
    }
    emit();
  } catch {
    // 저장된 내용이 깨져 있으면 비어 있는 것으로 시작한다.
  }
}

/** 저장된 내용을 읽어 오는 중에 누른 항목이 사라지지 않도록, 변경은 읽기가 끝난 뒤에 반영한다. */
const ready = hydrate();

async function change(planId: string, instructionId: string | null, legacy?: { planId: string; ids: readonly string[] }) {
  await ready;
  if (instructionId === null) {
    for (const key of doneByPlan.keys()) {
      if (key === planId || key.startsWith(`${planId}::`)) doneByPlan.delete(key);
    }
  } else {
    const current = doneByPlan.get(planId) ?? EMPTY;
    const checked = legacy ? checklistDone(current, doneByPlan.get(legacy.planId) ?? EMPTY, legacy.ids, instructionId)
      : current.has(instructionId);
    const next = changeChecklist(current, instructionId, checked);
    doneByPlan.set(planId, next);
  }
  emit();
  save();
}

/** 내 일정에서 안내문을 뺄 때 그 안내문의 체크 기록도 지운다. */
export function clearChecklist(planId: string) {
  void change(planId, null);
}

export function useChecklist(planId: string, scheduleKey?: string, legacyIds: readonly string[] = []) {
  const storageKey = checklistKey(planId, scheduleKey);
  // 변경 전까지 같은 참조를 돌려줘야 하므로 불변 Set을 통째로 교체한다.
  const done = useSyncExternalStore(
    subscribe,
    () => doneByPlan.get(storageKey) ?? EMPTY,
    () => EMPTY,
  );
  const legacy = useSyncExternalStore(subscribe, () => doneByPlan.get(planId) ?? EMPTY, () => EMPTY);
  const legacyKey = JSON.stringify(legacyIds);
  const isDone = useCallback((instructionId: string) => checklistDone(done, legacy, legacyIds, instructionId),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [done, legacy, legacyKey]);
  const toggleDone = useCallback(
    (instructionId: string) => void change(storageKey, instructionId, { planId, ids: legacyIds }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [storageKey, planId, legacyKey],
  );
  return { isDone, toggleDone };
}
