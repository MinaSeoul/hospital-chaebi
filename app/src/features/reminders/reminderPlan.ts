import { formatTime } from '../plan/viewModel';
import { toDates, type PhoneEventDraft } from '../calendar/phoneEventDraft';

/**
 * 일정 알림 계획. 기기 기능을 쓰지 않는 순수 계산이라 어디서든 시험할 수 있다.
 * "언제, 무슨 말로 알릴지"만 정하고, 실제 알림 예약은 notifications.ts가 한다.
 */
export type OffsetId = 'at' | '1h' | '3h' | '1d';

/** 사용자가 고를 수 있는 알림 시점. 일정 시각을 기준으로 얼마나 앞서 알릴지 정한다. */
export const REMINDER_OFFSETS: { id: OffsetId; label: string; minutes: number }[] = [
  { id: 'at', label: '일정 시각에', minutes: 0 },
  { id: '1h', label: '1시간 전', minutes: 60 },
  { id: '3h', label: '3시간 전', minutes: 180 },
  { id: '1d', label: '하루 전', minutes: 24 * 60 },
];

/** 시간을 모르는(종일) 일정은 이 시각을 기준으로 알린다. */
export const ALL_DAY_HOUR = 9;

const TITLE: Record<OffsetId, string> = {
  at: '병원 일정 시간이에요',
  '1h': '1시간 뒤 병원 일정이 있어요',
  '3h': '3시간 뒤 병원 일정이 있어요',
  '1d': '내일 병원 일정이 있어요',
};

export interface PlannedReminder {
  offsetId: OffsetId;
  fireAt: Date;
  title: string;
  body: string;
}

/** 알림이 울릴 기준이 되는 일정 시각. 시각이 없으면 그날 오전 9시. 날짜가 잘못되면 null. */
export function eventStart(draft: PhoneEventDraft): Date | null {
  const dates = toDates(draft);
  if (!dates) return null;
  if (!dates.allDay) return dates.start;
  const d = dates.start;
  return new Date(d.getFullYear(), d.getMonth(), d.getDate(), ALL_DAY_HOUR, 0, 0, 0);
}

/** 지금보다 이만큼(초) 이후여야 알림을 만든다. 너무 임박한 알림은 예약 중에 지나갈 수 있다. */
const MIN_LEAD_SECONDS = 10;

export function planReminders(
  draft: PhoneEventDraft,
  offsets: OffsetId[],
  now: Date,
  needsReview = false,
): { planned: PlannedReminder[]; skipped: OffsetId[] } {
  const start = eventStart(draft);
  if (!start) return { planned: [], skipped: [...offsets] };

  const timeText = draft.startTime && formatTime(draft.startTime) ? (formatTime(draft.startTime) as string) : '시간 미정';
  const body =
    [timeText, draft.title, draft.location].filter(Boolean).join(' · ') + (needsReview ? ' (날짜·시간 확인 필요)' : '');

  const planned: PlannedReminder[] = [];
  const skipped: OffsetId[] = [];
  for (const id of offsets) {
    const def = REMINDER_OFFSETS.find((o) => o.id === id);
    if (!def) continue;
    const fireAt = new Date(start.getTime() - def.minutes * 60 * 1000);
    if (fireAt.getTime() - now.getTime() < MIN_LEAD_SECONDS * 1000) skipped.push(id);
    else planned.push({ offsetId: id, fireAt, title: TITLE[id], body });
  }
  planned.sort((a, b) => a.fireAt.getTime() - b.fireAt.getTime());
  return { planned, skipped };
}
