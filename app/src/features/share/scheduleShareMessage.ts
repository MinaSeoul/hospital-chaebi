import { formatDate, formatTime, type EventView } from '../plan/viewModel';
import type { ManualSchedule } from '../schedule/manualSchedule';

export type ShareDraft =
  | { status: 'ready'; summary: string; place: string | null }
  | { status: 'review'; message: string };

const MAX_MESSAGE_LENGTH = 200;

function buildDraft(
  dateKey: string | null,
  startTime: string | null,
  endTime: string | null,
  place: string | null,
  needsReview = false,
): ShareDraft {
  const date = formatDate(dateKey);
  if (!date || needsReview) {
    return { status: 'review', message: '날짜와 시간을 먼저 확인해 주세요.' };
  }

  const start = formatTime(startTime);
  const end = formatTime(endTime);
  const time = start && end ? `${start} ~ ${end}` : (start ?? '시간 미정');
  return {
    status: 'ready',
    summary: `병원 일정\n${date.yearText} ${date.dateText}\n${time}`,
    place: place?.replace(/\s+/g, ' ').trim() || null,
  };
}

export function eventShareDraft(event: EventView, hospital: string | null): ShareDraft {
  const place = event.details.find(detail => detail.label === '장소')?.text;
  const location = [...new Set([hospital?.trim(), place?.trim()].filter(Boolean))].join(' ');
  const needsReview = event.dateReview.needsReview
    || event.times.some(time => time.review.needsReview)
    || event.candidateGroups.some(group => group.pick?.kind === 'date' || group.pick?.kind === 'time');

  return buildDraft(event.dateKey, event.startTime, event.endTime, location, needsReview);
}

export function manualShareDraft(schedule: ManualSchedule): ShareDraft {
  return buildDraft(schedule.dateKey, schedule.time, null, schedule.place);
}

export function shareMessage(draft: Extract<ShareDraft, { status: 'ready' }>, includePlace: boolean): string {
  if (!includePlace || !draft.place) return draft.summary;

  const prefix = `${draft.summary}\n장소 `;
  if (prefix.length + draft.place.length <= MAX_MESSAGE_LENGTH) return prefix + draft.place;

  // Count UTF-16 units conservatively and never split a surrogate pair.
  const limit = MAX_MESSAGE_LENGTH - prefix.length - 1;
  let place = '';
  for (const character of draft.place) {
    if (place.length + character.length > limit) break;
    place += character;
  }
  return `${prefix}${place.trimEnd()}…`;
}
