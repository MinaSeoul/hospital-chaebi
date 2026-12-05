/** 서버 AI가 정한 안내 배치(묶음·제목·이모지). 안내 문장은 오가지 않고 id로만 가리킨다. */
export interface LayoutMark {
  emoji: string;
  prohibited: boolean;
}

export interface LayoutGroup extends LayoutMark {
  title: string;
  itemIds: string[];
}

export interface ItemLayout {
  /** 묶음 이모지와 다른 세부 이모지. 없으면 null(글만 보여 준다) */
  mark: LayoutMark | null;
  /** 로즈색으로 칠할 원문 속 낱말(AI가 병원 안내문 맥락으로 고른 것) */
  keywords: string[];
}

export interface GuideLayout {
  groups: LayoutGroup[];
  items: ReadonlyMap<string, ItemLayout>;
}

export interface LayoutRequestItem {
  id: string;
  category: string;
  text: string;
  condition: string | null;
}

const isMark = (v: unknown): v is { emoji: string; prohibited: boolean } =>
  !!v && typeof v === 'object' && typeof (v as LayoutMark).emoji === 'string' && typeof (v as LayoutMark).prohibited === 'boolean';

/**
 * 서버 응답을 읽는다. 요청한 안내가 모두 정확히 한 번씩 묶음에 들어 있지 않으면 null(종류별 묶음으로 보여 준다).
 * 약(💊 💉)에는 서버가 true를 보내도 빨간 X를 붙이지 않는다.
 */
export function parseGuideLayout(raw: unknown, ids: readonly string[]): GuideLayout | null {
  if (!raw || typeof raw !== 'object') return null;
  const { groups, items } = raw as { groups?: unknown; items?: unknown };
  if (!Array.isArray(groups) || !Array.isArray(items) || groups.length === 0) return null;
  const wanted = new Set(ids);
  const seen = new Set<string>();
  const out: LayoutGroup[] = [];
  for (const g of groups) {
    if (!isMark(g)) return null;
    const { title, item_ids: itemIds } = g as { title?: unknown; item_ids?: unknown };
    if (typeof title !== 'string' || !title.trim() || !Array.isArray(itemIds) || itemIds.length === 0) return null;
    for (const id of itemIds) {
      if (typeof id !== 'string' || !wanted.has(id) || seen.has(id)) return null;
      seen.add(id);
    }
    out.push({ title: title.trim(), emoji: g.emoji, prohibited: safeProhibited(g), itemIds: itemIds as string[] });
  }
  if (seen.size !== wanted.size) return null;
  const groupEmoji = new Map(out.flatMap((g) => g.itemIds.map((id) => [id, g.emoji] as const)));
  const layouts = new Map<string, ItemLayout>();
  for (const row of items) {
    const id = (row as { id?: unknown })?.id;
    if (!isMark(row) || typeof id !== 'string' || !wanted.has(id)) return null;
    const raw = (row as { keywords?: unknown }).keywords;
    const keywords = Array.isArray(raw) ? raw.filter((k): k is string => typeof k === 'string' && k.trim() !== '') : [];
    // 묶음 제목과 같은 이모지는 줄마다 되풀이하지 않는다.
    const mark = row.emoji && row.emoji !== groupEmoji.get(id) ? { emoji: row.emoji, prohibited: safeProhibited(row) } : null;
    layouts.set(id, { mark, keywords });
  }
  if (layouts.size !== wanted.size) return null;
  return { groups: out, items: layouts };
}

const NEVER_PROHIBITED = new Set(['💊', '💉']);
function safeProhibited(mark: LayoutMark): boolean {
  return mark.prohibited && !NEVER_PROHIBITED.has(mark.emoji);
}
