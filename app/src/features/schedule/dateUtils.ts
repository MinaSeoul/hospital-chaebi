/** 날짜 도우미. 모든 날짜는 기기의 현지 날짜를 "YYYY-MM-DD" 글자로 다룬다. */

export const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토'] as const;

const pad = (n: number) => String(n).padStart(2, '0');

export function toDateKey(year: number, month: number, day: number): string {
  return `${year}-${pad(month)}-${pad(day)}`;
}

export function todayKey(now: Date = new Date()): string {
  return toDateKey(now.getFullYear(), now.getMonth() + 1, now.getDate());
}

export function parseDateKey(key: string): { year: number; month: number; day: number } | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(key);
  if (!m) return null;
  return { year: Number(m[1]), month: Number(m[2]), day: Number(m[3]) };
}

export function daysInMonth(year: number, month: number): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate();
}

/** 0(일)~6(토) */
export function weekdayOf(year: number, month: number, day: number): number {
  return new Date(Date.UTC(year, month - 1, day)).getUTCDay();
}

export function addMonths(year: number, month: number, delta: number): { year: number; month: number } {
  const index = year * 12 + (month - 1) + delta;
  return { year: Math.floor(index / 12), month: (index % 12) + 1 };
}

/** "4월 17일 (월)" */
export function dateLabel(key: string): string | null {
  const p = parseDateKey(key);
  if (!p) return null;
  return `${p.month}월 ${p.day}일 (${WEEKDAYS[weekdayOf(p.year, p.month, p.day)]})`;
}
