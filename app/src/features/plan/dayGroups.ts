import type { EventView } from './viewModel';

export interface DayGroupView {
  key: string;
  events: EventView[];
}

export function groupByDay(events: readonly EventView[]): DayGroupView[] {
  const groups: DayGroupView[] = [];
  const undated: EventView[] = [];
  for (const event of events) {
    if (!event.dateKey || !event.dateText) {
      undated.push(event);
      continue;
    }
    const last = groups[groups.length - 1];
    if (last && last.key === event.dateKey) last.events.push(event);
    else groups.push({ key: event.dateKey, events: [event] });
  }
  if (undated.length) groups.push({ key: 'undated', events: undated });
  return groups;
}
