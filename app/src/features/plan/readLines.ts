import { allInstructions, type EventView, type PlanView } from './viewModel';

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

function eventLines(e: EventView): string[] {
  const time = e.times.find((t) => t.text)?.text;
  const lines = [
    `${e.dateText ?? '날짜를 확인해 주세요'}, ${time ?? '시간을 확인해 주세요'}에 ${e.title} 일정이 있어요.`,
  ];
  for (const d of e.details) {
    if (d.text) lines.push(`${d.label}: ${d.text}`);
  }
  for (const i of e.instructions) {
    if (i.review.needsReview) lines.push('확인이 필요한 준비사항이에요.');
    lines.push([i.condition, i.text].filter(Boolean).join('. '));
  }
  return lines;
}

export function buildReadContent(view: PlanView, scope: string): ReadContent {
  if (scope.startsWith('event:')) {
    const event = view.events.find((e) => e.id === scope.slice(6));
    return { title: event?.title ?? '듣기', lines: event ? eventLines(event) : [] };
  }
  const lines = view.events.flatMap(eventLines);
  const linked = new Set(view.events.flatMap((e) => e.instructions.map((i) => i.id)));
  for (const i of allInstructions(view)) if (!linked.has(i.id)) lines.push(i.text);
  return { title: view.hospital ?? '듣기', lines };
}
