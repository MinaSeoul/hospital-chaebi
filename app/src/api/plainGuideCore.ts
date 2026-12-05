import type { Instruction, VisitEvent, VisitPlan } from '../types/visitPlan';
import { instructionReviews } from '../features/plan/instructionReview';
import { stripListMarks } from '../features/plan/tidyText';

export const MAX_ITEMS_PER_REQUEST = 30;

export interface PlainRequestItem {
  id: string;
  category: string;
  text: string;
  condition: string | null;
  protected_terms: string[];
}

export interface PlainGuide {
  plainText: string | null;
  reason: string | null;
}

export type PlainSender = (items: PlainRequestItem[]) => Promise<unknown>;

export class PlainGuideUnavailableError extends Error {
  constructor(public readonly code: string) {
    super(code);
    this.name = 'PlainGuideUnavailableError';
  }
}

export function canSimplify(instruction: Instruction): boolean {
  return !instructionReviews(instruction).contentReview.needsReview && instruction.text.trim().length > 0;
}

const compact = (text: string) => text.replace(/\s+/g, '').toLowerCase();

function protectedTerms(instruction: Instruction, events: readonly VisitEvent[]): string[] {
  const text = compact(instruction.text);
  const names = events
    .filter((e) => instruction.applies_to?.includes(e.event_id))
    .map((e) => e.fields.exam_name)
    .filter((f) => f && !f.needs_review && f.value)
    .map((f) => f!.value!.trim())
    .filter((name) => name && text.includes(compact(name)));
  return [...new Set(names)].slice(0, 10);
}

export function plainRequestItems(
  instructions: readonly Instruction[],
  events: readonly VisitEvent[] = [],
): PlainRequestItem[] {
  return instructions.filter(canSimplify).map((i) => ({
    id: i.instruction_id,
    category: i.category,
    text: i.text,
    condition: i.condition,
    protected_terms: protectedTerms(i, events),
  }));
}

export function planRequestItems(plan: VisitPlan): PlainRequestItem[] {
  return plainRequestItems(plan.instructions, plan.events);
}

/** 쉬운 말이 원문과 같다고 보고 원문을 그대로 보여 줄 때의 사유. 사용자에게 '원문 그대로예요'를 표시하지 않는다. */
export const SAME_AS_ORIGINAL = 'same_as_original';

// 문장 끝 어미(띄어쓰기를 뺀 뒤). '금식하시기 바랍니다'와 '금식하세요'처럼 어미만 다르면 같은 문장으로 본다.
const ENDINGS = '하여주시기바랍니다|해주시기바랍니다|하시기바랍니다|주시기바랍니다|시기바랍니다|바랍니다|부탁드립니다'
  + '|하여주십시오|해주십시오|하십시오|주십시오|십시오|해주세요|하세요|주세요|세요'
  + '|합니다|해요|입니다|이에요|예요|됩니다|돼요|한다|하다|이다|다|요';
const ENDING = new RegExp(`(?:${ENDINGS})$`);
const ONLY_ENDING = new RegExp(`^(?:${ENDINGS})$`);
const LIST_NUMBER = /(^|\s)\d{1,2}[.)](?!\d)/g;
const NOT_LETTER = /[^0-9A-Za-z가-힣]/g;

function sentenceStems(text: string): string {
  const parts: string[] = [];
  for (const raw of stripListMarks(text).replace(LIST_NUMBER, '$1').split(/[.!?。\n]+/)) {
    const part = raw.replace(NOT_LETTER, '');
    // '제출해\n주십시오'처럼 줄바꿈으로 어미만 다음 줄로 넘어간 경우 앞 줄에 붙인다.
    if (parts.length && ONLY_ENDING.test(part)) parts[parts.length - 1] += part;
    else if (part) parts.push(part);
  }
  return parts.map((part) => part.replace(ENDING, '')).join('');
}

/**
 * 띄어쓰기·문장부호·목록 기호와 문장 끝 어미를 빼고 비교해 같으면 쉬운 말로 바꾼 의미가 없다고 본다.
 * 같다고 잘못 보더라도 원문이 보일 뿐이므로 안전한 쪽으로 틀린다.
 */
export function sameAsOriginal(original: string, plainText: string, condition: string | null = null): boolean {
  const stem = sentenceStems(original);
  const conditionStem = condition ? sentenceStems(condition) : '';
  const source = conditionStem && !stem.includes(conditionStem) ? conditionStem + stem : stem;
  return source !== '' && source === sentenceStems(plainText);
}

function cacheKey(item: PlainRequestItem): string {
  return JSON.stringify([item.category, item.text, item.condition, item.protected_terms]);
}

export function parsePlainResponse(body: unknown): Map<string, PlainGuide> {
  const rows = (body as { items?: unknown } | null)?.items;
  if (!Array.isArray(rows)) throw new PlainGuideUnavailableError('invalid_response');
  const result = new Map<string, PlainGuide>();
  for (const row of rows) {
    const r = row as { id?: unknown; plain_text?: unknown; reason?: unknown };
    if (typeof r?.id !== 'string') continue;
    const plainText = typeof r.plain_text === 'string' && r.plain_text.trim() !== '' ? r.plain_text : null;
    const reason = typeof r.reason === 'string' ? r.reason : plainText ? null : 'kept_original';
    result.set(r.id, { plainText, reason });
  }
  return result;
}

export function createPlainGuideFetcher(send: PlainSender) {
  const cache = new Map<string, PlainGuide>();

  async function fetchPlainGuides(items: readonly PlainRequestItem[]): Promise<Map<string, PlainGuide>> {
    const result = new Map<string, PlainGuide>();
    const pending = new Map<string, PlainRequestItem>();
    for (const item of items) {
      const cached = cache.get(cacheKey(item));
      if (cached) result.set(item.id, cached);
      else if (!pending.has(cacheKey(item))) pending.set(cacheKey(item), item);
    }
    const unique = [...pending.values()];
    for (let start = 0; start < unique.length; start += MAX_ITEMS_PER_REQUEST) {
      const batch = unique.slice(start, start + MAX_ITEMS_PER_REQUEST);
      const answers = parsePlainResponse(await send(batch));
      for (const item of batch) {
        const answer = answers.get(item.id) ?? { plainText: null, reason: 'kept_original' };
        cache.set(cacheKey(item), answer.plainText && sameAsOriginal(item.text, answer.plainText, item.condition)
          ? { plainText: null, reason: SAME_AS_ORIGINAL } : answer);
      }
    }
    for (const item of items) {
      if (!result.has(item.id)) result.set(item.id, cache.get(cacheKey(item))!);
    }
    return result;
  }

  return { fetchPlainGuides, clear: () => cache.clear() };
}
