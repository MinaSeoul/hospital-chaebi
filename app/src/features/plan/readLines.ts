import { tidyText } from './tidyText';
import { allInstructions, type EventView, type InstructionView, type PlanView } from './viewModel';
import { eventTimeLabel } from './eventDisplay';
import { stripListMarks } from './tidyText';

/**
 * "듣기" 화면에서 읽을 문장 만들기.
 * 새 정보를 만들지 않고, 화면에 이미 있는 값(날짜·시간·장소·안내 문장)만 짧은 문장으로 옮긴다.
 *
 * scope: 'all' | 'event:<일정 id>'
 */
export interface ReadContent {
  title: string;
  lines: string[];
}

function instructionLines(item: InstructionView): string[] {
  if (item.referenceTitle) return [`${item.referenceTitle}는 안내문 사진에서 볼 수 있어요.`];
  const text = tidyText(item.text);
  const condition = item.condition && !text.replace(/\s/g, '').includes(tidyText(item.condition).replace(/\s/g, ''))
    ? tidyText(item.condition) : null;
  return [item.review.needsReview ? item.review.message ?? '안내문과 비교해 주세요.' : null,
    [condition, stripListMarks(item.text)].filter(Boolean).join('. ')].filter((line): line is string => !!line);
}

function eventLines(e: EventView): string[] {
  const time = e.times.find((t) => t.text)?.text;
  const lines = [
    ...(e.dateReview.needsReview || e.times.some(t => t.review.needsReview) ? ['날짜나 시간에 확인이 필요한 내용이 있어요. 안내문과 비교해 주세요.'] : []),
    `${e.dateText ?? '날짜를 확인해 주세요'}${time ? `, ${time}` : ''}에 ${e.title} 일정이 있어요.`,
  ];
  if (!time) lines.push(eventTimeLabel(e) === '시각 미기재' ? '안내문에 시각이 적혀 있지 않아요.' : '시간을 확인해 주세요.');
  for (const d of e.details) {
    if (d.text) lines.push(`${d.label}: ${d.text}${d.review.needsReview ? '. 이 내용은 안내문에서 확인해 주세요.' : ''}`);
  }
  for (const i of e.instructions) lines.push(...instructionLines(i));
  return lines;
}

export function buildReadContent(view: PlanView, scope: string, linked: readonly InstructionView[] = []): ReadContent {
  if (scope.startsWith('event:')) {
    const event = view.events.find((e) => e.id === scope.slice(6));
    if (!event) return { title: '듣기', lines: [] };
    const key = (i: InstructionView) => JSON.stringify([i.text, i.condition, i.review.message]);
    const instructions = [...new Map([...event.instructions, ...linked].map(i => [key(i), i])).values()];
    return { title: event.title, lines: eventLines({ ...event, instructions }) };
  }
  const lines = view.events.flatMap(eventLines);
  const assigned = new Set(view.events.flatMap((e) => e.instructions.map((i) => i.id)));
  for (const i of allInstructions(view)) if (!assigned.has(i.id)) lines.push(...instructionLines(i));
  return { title: view.hospital ?? '듣기', lines };
}
