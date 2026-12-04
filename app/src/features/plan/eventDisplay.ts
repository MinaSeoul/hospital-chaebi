import type { EventView } from './viewModel';
import { needsInstructionAction } from './instructionAttention';

const normalize = (value: string) => value.replace(/\s+/g, ' ').trim();

/** 같은 출처의 채혈 항목을 목록에서만 묶는다. 각 일정과 준비사항은 변경하지 않는다. */
export function bloodTestGroupKey(event: EventView): string | null {
  const place = event.details.find(field => field.key === 'location');
  if (event.kindLabel !== '검사' || !event.dateKey || event.dateReview.needsReview
    || !place?.text || place.review.needsReview || !/채혈\s*실/u.test(place.text)
    || !event.examName?.text || event.examName.review.needsReview
    || event.times.some(time => time.review.needsReview)) return null;
  if (/재채혈|\d+\s*차|(?:식후|부하|투여|주사)\s*(?:전|후)|\d+\s*(?:분|시간)\s*후/u.test(event.title)) return null;
  const evidence = [...event.dateEvidence, ...place.evidence, ...event.examName.evidence];
  const sources = evidence.map(item => item.image && `${item.image.sourceDocumentId}:${item.image.sourcePage}`);
  if (!sources.length || sources.some(source => !source) || new Set(sources).size !== 1) return null;
  const clocks = event.times.map(time => [time.label, time.text]);
  return JSON.stringify([sources[0], event.dateKey, normalize(place.text), clocks]);
}

export function displayGroups<T extends { displayGroupKey?: string | null }>(items: readonly T[]): T[][] {
  const groups: T[][] = [], byKey = new Map<string, T[]>();
  for (const item of items) {
    const key = item.displayGroupKey;
    let group = key ? byKey.get(key) : undefined;
    if (!group) {
      group = []; groups.push(group);
      if (key) byKey.set(key, group);
    }
    group.push(item);
  }
  return groups;
}

export function eventTimeLabel(event: Pick<EventView, 'times'>): string {
  return event.times.some(time => time.review.needsReview) ? '시간 확인 필요' : '시각 미기재';
}

export function eventReviewKeys(event: EventView): string[] {
  return [
    ...(event.dateReview.needsReview ? [`${event.id}:date`] : []),
    ...(event.examName?.review.needsReview ? [`${event.id}:exam_name`] : []),
    ...event.details.filter(field => field.review.needsReview).map(field => `${event.id}:${field.key}`),
    ...event.times.flatMap((time, index) => time.review.needsReview && !event.unaskedTimes?.includes(index) ? [`${event.id}:time:${index}`] : []),
    ...event.instructions.filter(needsInstructionAction).map(item => `instruction:${item.id}`),
  ];
}

/** 공통 안내는 목록에서 한 번 세고, 각 일정 상세에서는 모두 확인할 수 있게 한다. */
export function withInstructionReviewCounts(events: readonly EventView[]): EventView[] {
  const seen = new Set<string>();
  return events.map(event => {
    let sharedReviewCount = 0;
    for (const item of event.instructions.filter(needsInstructionAction)) {
      if (seen.has(item.id)) sharedReviewCount += 1;
      else seen.add(item.id);
    }
    return { ...event, reviewCount: eventReviewKeys(event).length - sharedReviewCount, sharedReviewCount };
  });
}
