import { useSyncExternalStore } from 'react';
import { readStored, writeStored } from '../schedule/storage';
import { applyAutomaticLinks, linkTargets, withoutTarget, type InstructionLinks, type LinkCandidate, type LinkResult } from './preparationLinks';

interface State { hydrated: boolean; links: InstructionLinks; results: Record<string, { request: string; result: LinkResult }> }
let state: State = { hydrated: false, links: {}, results: {} };
const listeners = new Set<() => void>();
let persistence = Promise.resolve();
function set(next: State) {
  state = next;
  listeners.forEach(listener => listener());
  if (next.hydrated) {
    const saved = JSON.stringify(next);
    persistence = persistence.catch(() => undefined).then(() => writeStored(saved, 'preparation-links'));
  }
}
const ready = (async () => {
  const raw = await readStored('preparation-links');
  let links: InstructionLinks = {};
  let results: State['results'] = {};
  try {
    const parsed = JSON.parse(raw ?? '{}');
    for (const [plan, items] of Object.entries(parsed.links ?? {})) {
      if (!items || typeof items !== 'object') continue;
      const valid = Object.entries(items).filter(([, value]) => value &&
        ['manual', 'automatic'].includes(value.mode) &&
        (Array.isArray(value.targets) || value.target === null || typeof value.target === 'string') &&
        linkTargets(value).every(t => typeof t.key === 'string' && (t.revision === null || typeof t.revision === 'string')))
        .map(([id, value]) => [id, { targets: linkTargets(value), mode: value.mode,
          ...(typeof value.excludedFor === 'string' ? { excludedFor: value.excludedFor } : {}) }]);
      links[plan] = Object.fromEntries(valid);
    }
    for (const [id, item] of Object.entries(parsed.results ?? {}) as [string, State['results'][string]][]) {
      if (typeof item?.request === 'string' && item.result?.plan_id === id && Array.isArray(item.result.decisions)) results[id] = item;
    }
  } catch { /* Invalid local records are discarded. */ }
  set({ hydrated: true, links, results });
})();

export function usePreparationLinks() {
  return useSyncExternalStore(listener => { listeners.add(listener); return () => listeners.delete(listener); }, () => state, () => state);
}
export async function acceptLinkResult(request: string, result: LinkResult, candidates: LinkCandidate[]) {
  await ready;
  set({ ...state, results: { ...state.results, [result.plan_id]: { request, result } }, links: {
    ...state.links, [result.plan_id]: applyAutomaticLinks(state.links[result.plan_id] ?? {}, result, candidates),
  } });
}
export async function chooseInstructionTarget(planId: string, instructionId: string, target: LinkCandidate | null) {
  return chooseInstructionTargets(planId, instructionId, target ? [target] : []);
}
export async function chooseInstructionTargets(planId: string, instructionId: string, targets: LinkCandidate[]) {
  return chooseInstructionGroup(planId, [instructionId], targets);
}
export async function chooseInstructionGroup(planId: string, instructionIds: string[], targets: LinkCandidate[]) {
  await ready;
  const selection = [...new Map(targets.map(t => [t.key, { key: t.key, revision: t.revision }])).values()];
  const updates = Object.fromEntries(instructionIds.map(id => [id, { targets: selection, mode: 'manual' as const }]));
  set({ ...state, links: { ...state.links, [planId]: { ...state.links[planId], ...updates } } });
}
export async function unlinkInstructionTarget(planId: string, instructionId: string, key: string) {
  await ready;
  set({ ...state, links: { ...state.links, [planId]: { ...state.links[planId],
    [instructionId]: withoutTarget(state.links[planId]?.[instructionId], key),
  } } });
}
export async function forgetPreparationLinks(planId: string) {
  await ready;
  const links = { ...state.links }, results = { ...state.results };
  delete links[planId]; delete results[planId];
  set({ ...state, links, results });
}
