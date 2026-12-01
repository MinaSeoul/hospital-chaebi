import type { Instruction, VisitEvent, VisitPlan } from '../types/visitPlan';
import { instructionReviews } from '../features/plan/instructionReview';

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
        cache.set(cacheKey(item), answers.get(item.id) ?? { plainText: null, reason: 'kept_original' });
      }
    }
    for (const item of items) {
      if (!result.has(item.id)) result.set(item.id, cache.get(cacheKey(item))!);
    }
    return result;
  }

  return { fetchPlainGuides, clear: () => cache.clear() };
}
