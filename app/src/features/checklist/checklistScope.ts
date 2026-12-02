export function checklistKey(planId: string, scheduleKey?: string): string {
  return scheduleKey ? `${planId}::${scheduleKey}` : planId;
}

export function checklistDone(done: ReadonlySet<string>, legacy: ReadonlySet<string>, legacyIds: readonly string[], id: string): boolean {
  return done.has(id) || (!done.has(`!${id}`) && legacyIds.includes(id) && legacy.has(id));
}

export function changeChecklist(done: ReadonlySet<string>, id: string, checked: boolean): ReadonlySet<string> {
  const next = new Set(done);
  next.delete(checked ? id : `!${id}`);
  next.add(checked ? `!${id}` : id);
  return next;
}
