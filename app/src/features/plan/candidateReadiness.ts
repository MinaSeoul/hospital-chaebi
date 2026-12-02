export function candidateReadiness(planIds: readonly string[], loaded: ReadonlyMap<string, unknown>) {
  return {
    loading: planIds.some(id => !loaded.has(id)),
    incomplete: planIds.some(id => loaded.get(id) === 'error'),
  };
}
