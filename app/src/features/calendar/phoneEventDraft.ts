import { formatTime, type ContactView, type EventView } from '../plan/viewModel';
import { stripListMarks } from '../plan/tidyText';
import { manualLocation, type ManualSchedule } from '../schedule/manualSchedule';

/**
 * 휴대폰 달력에 넣을 일정 초안. 화면 값에서 만들고, 달력 앱(기기)이 열리면 사용자가 마지막으로 확인·수정한다.
 * 이 파일은 기기 기능을 쓰지 않는 순수 변환이라 어디서든 시험할 수 있다.
 */
export interface PhoneEventDraft {
  title: string;
  /** "YYYY-MM-DD" */
  dateKey: string;
  /** "HH:MM". 없으면 종일 일정으로 넣는다 */
  startTime: string | null;
  endTime: string | null;
  location: string | null;
  notes: string | null;
}

/** 초안을 만들 수 없을 때 이유를 쉬운 말로 돌려준다. */
export type DraftResult =
  | { ok: true; draft: PhoneEventDraft; needsReview: boolean }
  | { ok: false; reason: string };

const NO_DATE = '날짜를 확인할 수 없는 일정은 달력에 넣을 수 없어요. 날짜를 먼저 확인해 주세요.';

/** 시각을 알 수 없을 때 달력에 잡을 기본 길이(분). 달력 앱에서 사용자가 바꿀 수 있다. */
export const DEFAULT_DURATION_MINUTES = 60;

/** 안내문에서 읽은 일정 → 달력 초안. 날짜가 없으면 만들지 않는다. */
export function draftFromEvent(
  event: EventView,
  hospital: string | null,
  contacts: ContactView[] = [],
): DraftResult {
  if (!event.dateKey) return { ok: false, reason: NO_DATE };

  const place = event.details.find((d) => d.label === '장소')?.text ?? null;
  const title = event.title === event.kindLabel && hospital ? `${hospital} ${event.title}` : event.title;

  const notes: string[] = ['병원채비에서 넣은 일정이에요.'];
  if (event.instructions.length > 0) {
    notes.push('', '[준비사항]');
    for (const i of event.instructions) notes.push(`- ${i.categoryLabel}: ${stripListMarks(i.text)}`);
  }
  const phone = contacts.find((c) => c.value);
  if (phone) notes.push('', `[문의] ${phone.label} ${phone.value}`);

  return {
    ok: true,
    // 날짜나 시간을 앱이 확신하지 못한 일정은 사용자가 한 번 더 확인한 뒤에만 넣는다.
    needsReview: event.dateReview.needsReview || event.times.some((t) => t.review.needsReview),
    draft: {
      title,
      dateKey: event.dateKey,
      startTime: event.startTime,
      endTime: event.endTime,
      location: [hospital, place].filter(Boolean).join(' ') || null,
      notes: notes.join('\n'),
    },
  };
}

/** 직접 입력한 일정 → 달력 초안. 사용자가 직접 정한 값이라 확인 단계는 필요 없다. */
export function draftFromManual(m: ManualSchedule): DraftResult {
  return {
    ok: true,
    needsReview: false,
    draft: {
      title: m.title,
      dateKey: m.dateKey,
      startTime: m.time,
      endTime: null,
      location: manualLocation(m),
      notes: m.memo ? `${m.memo}\n\n병원채비에서 넣은 일정이에요.` : '병원채비에서 넣은 일정이에요.',
    },
  };
}

/** 초안 → 달력에 넣을 시작·끝 시각. 시각이 없으면 종일 일정. 끝이 없거나 잘못되면 기본 길이를 쓴다. */
export function toDates(draft: PhoneEventDraft): { start: Date; end: Date; allDay: boolean } | null {
  const d = /^(\d{4})-(\d{2})-(\d{2})$/.exec(draft.dateKey);
  if (!d) return null;
  const [year, month, day] = [Number(d[1]), Number(d[2]) - 1, Number(d[3])];

  const at = (hhmm: string | null): Date | null => {
    if (!hhmm || !formatTime(hhmm)) return null;
    const [h, m] = hhmm.split(':').map(Number);
    return new Date(year, month, day, h, m, 0, 0);
  };

  const start = at(draft.startTime);
  if (!start) {
    return { start: new Date(year, month, day, 0, 0, 0, 0), end: new Date(year, month, day, 23, 59, 0, 0), allDay: true };
  }
  const given = at(draft.endTime);
  const end = given && given.getTime() > start.getTime() ? given : new Date(start.getTime() + DEFAULT_DURATION_MINUTES * 60 * 1000);
  return { start, end, allDay: false };
}
