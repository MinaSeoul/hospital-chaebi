export interface ManualSchedule {
  id: string;
  dateKey: string;
  time: string | null;
  title: string;
  hospital?: string | null;
  place: string | null;
  memo: string | null;
}

export type ManualScheduleInput = Omit<ManualSchedule, 'id'>;

export function validDate(value: string): boolean {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) return false;
  const [year, month, day] = match.slice(1).map(Number);
  const date = new Date(0);
  date.setUTCFullYear(year, month - 1, day);
  return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
}

export function validTime(value: string | null): boolean {
  return value === null || /^([01]\d|2[0-3]):[0-5]\d$/.test(value);
}

export function replaceManual(
  items: readonly ManualSchedule[], id: string, input: ManualScheduleInput,
): ManualSchedule[] {
  if (!items.some(item => item.id === id)) throw new Error('이 일정을 찾을 수 없어요.');
  const updated = { ...normalizeManual(input), id };
  return items.map(item => item.id === id ? updated : item);
}

export function normalizeManual(input: ManualScheduleInput): ManualScheduleInput {
  if (!input.title.trim()) throw new Error('일정 이름을 입력해 주세요.');
  if (!validDate(input.dateKey) || !validTime(input.time)) throw new Error('날짜와 시간을 확인해 주세요.');
  return { ...input, title: input.title.trim(), ...(input.hospital !== undefined ? { hospital: input.hospital?.trim() || null } : {}),
    place: input.place?.trim() || null, memo: input.memo?.trim() || null };
}

export function manualLocation(item: ManualSchedule): string | null {
  return [item.hospital, item.place].filter(Boolean).join(' ') || null;
}
