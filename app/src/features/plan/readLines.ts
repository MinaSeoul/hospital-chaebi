import { allInstructions, type EventView, type InstructionView, type PlanView } from './viewModel';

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
  const condition = item.condition && !item.text.replace(/\s/g, '').includes(item.condition.replace(/\s/g, ''))
    ? item.condition : null;
  return [item.review.needsReview ? item.review.message ?? '안내문과 비교해 주세요.' : null,
    [condition, item.text].filter(Boolean).join('. ')].filter((line): line is string => !!line);
}

function eventLines(e: EventView): string[] {
  const time = e.times.find((t) => t.text)?.text;
  const lines = [
    `${e.dateText ?? '날짜를 확인해 주세요'}, ${time ?? '시간을 확인해 주세요'}에 ${e.title} 일정이 있어요.`,
  ];
  for (const d of e.details) {
    if (d.text) lines.push(`${d.label}: ${d.text}`);
  }
  for (const i of e.instructions) lines.push(...instructionLines(i));
  return lines;
}

export function buildReadContent(view: PlanView, scope: string): ReadContent {
  if (scope.startsWith('event:')) {
    const event = view.events.find((e) => e.id === scope.slice(6));
    return { title: event?.title ?? '듣기', lines: event ? eventLines(event) : [] };
  }
  const lines = view.events.flatMap(eventLines);
  const linked = new Set(view.events.flatMap((e) => e.instructions.map((i) => i.id)));
  for (const i of allInstructions(view)) if (!linked.has(i.id)) lines.push(...instructionLines(i));
  return { title: view.hospital ?? '듣기', lines };
}
