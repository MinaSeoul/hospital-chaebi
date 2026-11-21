import { useCallback, useSyncExternalStore } from 'react';

/**
 * 준비사항 체크리스트 완료 상태.
 *
 * 지금은 메모리에만 저장한다. (앱을 다시 켜면 초기화됨)
 * 체크리스트 저장(SQLite)이 구현되면 이 파일의 저장소 부분만 교체한다.
 * 화면은 useChecklist()만 사용한다.
 */
type DoneSet = ReadonlySet<string>;

const EMPTY: DoneSet = new Set();
const doneByPlan = new Map<string, DoneSet>();
const listeners = new Set<() => void>();

function emit() {
  listeners.forEach((l) => l());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function toggle(planId: string, instructionId: string) {
  const prev = doneByPlan.get(planId) ?? EMPTY;
  const next = new Set(prev);
  if (next.has(instructionId)) next.delete(instructionId);
  else next.add(instructionId);
  doneByPlan.set(planId, next);
  emit();
}

export function useChecklist(planId: string) {
  // 변경 전까지 같은 참조를 돌려줘야 하므로 불변 Set을 통째로 교체한다.
  const done = useSyncExternalStore(
    subscribe,
    () => doneByPlan.get(planId) ?? EMPTY,
    () => EMPTY,
  );
  const isDone = useCallback((instructionId: string) => done.has(instructionId), [done]);
  const toggleDone = useCallback(
    (instructionId: string) => toggle(planId, instructionId),
    [planId],
  );
  return { isDone, toggleDone };
}
