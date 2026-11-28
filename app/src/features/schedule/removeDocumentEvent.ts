import type { ScheduleState } from './scheduleStore';

export function withoutDocumentEvent(state: ScheduleState, planId: string, eventId: string, allEventIds: string[]): ScheduleState {
  // Older registrations only stored the plan ID, which selected every event.
  const selected = state.selections[planId] ?? allEventIds;
  if (!state.planIds.includes(planId) || !selected.includes(eventId)) return state;

  const remaining = selected.filter(id => id !== eventId);
  const key = `d:${planId}:${eventId}`;
  return {
    ...state,
    planIds: remaining.length ? state.planIds : state.planIds.filter(id => id !== planId),
    selections: { ...state.selections, [planId]: remaining },
    guideLinks: Object.fromEntries(Object.entries(state.guideLinks).filter(([, target]) => target !== key)),
    mergedEvents: state.mergedEvents.filter(m => m.targetKey !== key && !(m.planId === planId && m.eventId === eventId)),
  };
}
