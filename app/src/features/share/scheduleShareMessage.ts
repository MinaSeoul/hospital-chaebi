import { stripDecorations } from '../plan/tidyText';
import { formatDate, formatTime, type EventView, type InstructionView } from '../plan/viewModel';
import { stripListMarks } from '../plan/tidyText';
import { manualLocation, type ManualSchedule } from '../schedule/manualSchedule';

/** 공유 문구에 넣는 준비사항 한 줄 */
export interface ShareInstruction {
  text: string;
  condition: string | null;
  important: boolean;
}

export type ShareDraft =
  | {
    status: 'ready';
    title: string;
    /** 예: "2026년 12월 4일 (금)" */
    date: string;
    /** 예: "오전 9:30" 또는 "오후 2:15 ~ 오후 3:00". 없으면 null */
    time: string | null;
    place: string | null;
    instructions: ShareInstruction[];
  }
  | { status: 'review'; message: string }
  | { status: 'loading'; message: string }
  | { status: 'unavailable'; message: string };

export function withPreparationReadiness(draft: ShareDraft, state: { loading: boolean; incomplete: boolean; canRetry?: boolean }): ShareDraft {
  if (state.loading) return { status: 'loading', message: '연결한 준비 안내를 불러오고 있어요.' };
  if (state.incomplete) return { status: 'unavailable', message: state.canRetry === false
    ? '연결한 안내문을 열 수 없어요. 보관함에서 안내문 상태를 확인한 뒤 공유해 주세요.'
    : '일부 준비 안내를 불러오지 못했어요. 잠시 후 다시 불러온 뒤 공유해 주세요.' };
  return draft;
}

const HEADER = '[병원채비] 병원 일정을 알려 드려요';
const FOOTER = '정확한 내용은 안내문을 확인해 주세요.';
const NO_TIME = '시간은 아직 정해지지 않았어요';

/** 줄바꿈·연속 공백을 한 칸으로 줄여 한 줄로 만든다. 비면 null */
function oneLine(value: string | null | undefined): string | null {
  return (value ? stripDecorations(value) : '').replace(/\s+/g, ' ').trim() || null;
}

/**
 * 확인이 필요한 준비사항은 빼고(틀린 금식 시간 등이 그대로 전달되지 않도록),
 * 같은 문구는 한 번만 넣으며, 꼭 지켜야 하는 항목을 앞에 둔다.
 */
function shareInstructions(items: readonly InstructionView[]): ShareInstruction[] {
  const seen = new Set<string>();
  const result: ShareInstruction[] = [];
  for (const item of items) {
    const text = oneLine(stripListMarks(item.text));
    if (!text || item.review.needsReview) continue;
    const condition = oneLine(item.condition);
    const key = `${text}\u0000${condition ?? ''}`;
    if (seen.has(key)) continue;
    seen.add(key);
    result.push({ text, condition, important: item.important });
  }
  return [...result.filter(item => item.important), ...result.filter(item => !item.important)];
}

function buildDraft(options: {
  title: string;
  dateKey: string | null;
  startTime: string | null;
  endTime: string | null;
  place: string | null;
  instructions: readonly InstructionView[];
  needsReview?: boolean;
}): ShareDraft {
  const date = formatDate(options.dateKey);
  if (!date || options.needsReview) {
    return { status: 'review', message: '날짜와 시간을 먼저 확인해 주세요.' };
  }

  const start = formatTime(options.startTime);
  const end = formatTime(options.endTime);
  return {
    status: 'ready',
    title: oneLine(options.title) ?? '병원 일정',
    date: `${date.yearText} ${date.dateText}`,
    time: start && end ? `${start} ~ ${end}` : start,
    place: oneLine(options.place),
    instructions: shareInstructions(options.instructions),
  };
}

/** 안내문 일정. `linked`는 이 일정에 연결한 다른 안내문의 준비사항이다. */
export function eventShareDraft(
  event: EventView,
  hospital: string | null,
  linked: readonly InstructionView[] = [],
): ShareDraft {
  const place = event.details.find(detail => detail.label === '장소')?.text;
  const location = [...new Set([oneLine(hospital), oneLine(place)].filter(Boolean))].join(' ');
  const needsReview = event.dateReview.needsReview
    || event.times.some(time => time.review.needsReview)
    || event.candidateGroups.some(group => group.pick?.kind === 'date' || group.pick?.kind === 'time');

  return buildDraft({
    title: event.title,
    dateKey: event.dateKey,
    startTime: event.startTime,
    endTime: event.endTime,
    place: location,
    instructions: [...event.instructions, ...linked],
    needsReview,
  });
}

/** 직접 입력 일정. 메모는 넣지 않는다. `linked`는 이 일정에 연결한 안내문의 준비사항이다. */
export function manualShareDraft(schedule: ManualSchedule, linked: readonly InstructionView[] = []): ShareDraft {
  return buildDraft({
    title: schedule.title,
    dateKey: schedule.dateKey,
    startTime: schedule.time,
    endTime: null,
    place: manualLocation(schedule),
    instructions: linked,
  });
}

/**
 * 카카오톡·문자로 보낼 문구. 병원·장소는 사용자가 켰을 때만 넣는다.
 *
 * [병원채비] 병원 일정을 알려 드려요
 *
 * 🩺 위내시경 검사
 * 📅 2026년 12월 4일 (금)
 * ⏰ 오전 9:30
 * 📍 가상병원 본관 2층
 *
 * ❗ 검사 전날 밤 9시부터 금식
 * • 신분증 지참
 *
 * 정확한 내용은 안내문을 확인해 주세요.
 */
export function shareMessage(draft: Extract<ShareDraft, { status: 'ready' }>, includePlace: boolean): string {
  const schedule = [
    `🩺 ${draft.title}`,
    `📅 ${draft.date}`,
    `⏰ ${draft.time ?? NO_TIME}`,
    ...(includePlace && draft.place ? [`📍 ${draft.place}`] : []),
  ].join('\n');
  const instructions = draft.instructions
    .map(item => `${item.important ? '❗' : '•'} ${item.text}${item.condition ? ` (${item.condition})` : ''}`)
    .join('\n');

  return [HEADER, schedule, instructions, FOOTER].filter(Boolean).join('\n\n');
}
