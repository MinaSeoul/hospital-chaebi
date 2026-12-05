/**
 * 서버 AI가 정한 안내 배치. AI는 안내를 할 일 하나씩의 조각으로 자르고, 조각을 묶음에 넣고,
 * 묶음 제목·이모지·강조 키워드·설명 여부를 정한다. 조각 글자는 서버가 원문에서 잘라 낸 그대로다.
 */
export interface LayoutMark {
  emoji: string;
  prohibited: boolean;
}

export interface LayoutGroup extends LayoutMark {
  title: string;
  /** 조각 id(‘안내id#번호’) */
  unitIds: string[];
}

export interface LayoutUnit {
  id: string;
  itemId: string;
  index: number;
  count: number;
  /** 원문에서 잘라 낸 글자 그대로 */
  text: string;
  /** 묶음 이모지와 다른 조각 이모지. 없으면 null(글만 보여 준다) */
  mark: LayoutMark | null;
  /** 로즈색으로 칠할 원문 속 낱말(AI가 병원 안내문 맥락으로 고른 것) */
  keywords: string[];
  /** 환자가 할 일이 없는 설명. 체크칸 없이 회색으로 보여 준다 */
  info: boolean;
  /** 병원에 가져갈 물건(준비물). 이 조각에만 체크칸을 둔다 */
  bring: boolean;
}

export interface GuideLayout {
  groups: LayoutGroup[];
  units: ReadonlyMap<string, LayoutUnit>;
}

export interface LayoutRequestItem {
  id: string;
  category: string;
  text: string;
  condition: string | null;
}

const isMark = (v: unknown): v is { emoji: string; prohibited: boolean } =>
  !!v && typeof v === 'object' && typeof (v as LayoutMark).emoji === 'string' && typeof (v as LayoutMark).prohibited === 'boolean';

const squash = (text: string) => text.replace(/\s+/g, '');

const NEVER_PROHIBITED = new Set(['💊', '💉']);
function safeProhibited(mark: LayoutMark): boolean {
  return mark.prohibited && !NEVER_PROHIBITED.has(mark.emoji);
}

function parseUnit(row: unknown): LayoutUnit | null {
  if (!isMark(row)) return null;
  const r = row as Partial<{ id: unknown; item_id: unknown; index: unknown; count: unknown; text: unknown; keywords: unknown; info: unknown; bring: unknown }>;
  if (typeof r.id !== 'string' || typeof r.item_id !== 'string' || typeof r.text !== 'string' || !r.text.trim()
    || typeof r.index !== 'number' || typeof r.count !== 'number' || r.id !== `${r.item_id}#${r.index}`) return null;
  const keywords = Array.isArray(r.keywords) ? r.keywords.filter((k): k is string => typeof k === 'string' && k.trim() !== '') : [];
  return {
    id: r.id, itemId: r.item_id, index: r.index, count: r.count, text: r.text, keywords, info: r.info === true, bring: r.bring === true && r.info !== true,
    mark: row.emoji ? { emoji: row.emoji, prohibited: safeProhibited(row) } : null,
  };
}

/**
 * 서버 응답을 읽는다. 다음 중 하나라도 어긋나면 null(종류별 묶음으로 보여 준다).
 * - 요청한 안내의 조각을 순서대로 이어 붙이면 원문과 같아야 한다(공백 차이만 허용).
 * - 모든 조각이 정확히 한 묶음에 한 번씩 들어 있어야 한다.
 * 약(💊 💉)에는 서버가 true를 보내도 빨간 X를 붙이지 않는다.
 */
export function parseGuideLayout(raw: unknown, items: readonly LayoutRequestItem[]): GuideLayout | null {
  if (!raw || typeof raw !== 'object') return null;
  const { groups, units } = raw as { groups?: unknown; units?: unknown };
  if (!Array.isArray(groups) || !Array.isArray(units) || groups.length === 0) return null;

  const byId = new Map<string, LayoutUnit>();
  for (const row of units) {
    const unit = parseUnit(row);
    if (!unit || byId.has(unit.id)) return null;
    byId.set(unit.id, unit);
  }
  for (const item of items) {
    const pieces = [...byId.values()].filter((u) => u.itemId === item.id).sort((a, b) => a.index - b.index);
    if (pieces.length === 0 || pieces.some((u, i) => u.index !== i || u.count !== pieces.length)) return null;
    if (squash(pieces.map((u) => u.text).join('')) !== squash(item.text)) return null;
  }
  if ([...byId.values()].some((u) => !items.some((i) => i.id === u.itemId))) return null;

  const seen = new Set<string>();
  const out: LayoutGroup[] = [];
  for (const g of groups) {
    if (!isMark(g)) return null;
    const { title, item_ids: unitIds } = g as { title?: unknown; item_ids?: unknown };
    if (typeof title !== 'string' || !title.trim() || !Array.isArray(unitIds) || unitIds.length === 0) return null;
    for (const id of unitIds) {
      if (typeof id !== 'string' || !byId.has(id) || seen.has(id)) return null;
      seen.add(id);
    }
    out.push({ title: title.trim(), emoji: g.emoji, prohibited: safeProhibited(g), unitIds: unitIds as string[] });
  }
  if (seen.size !== byId.size) return null;
  // 묶음 제목과 같은 이모지는 줄마다 되풀이하지 않는다.
  for (const g of out) {
    for (const id of g.unitIds) {
      const unit = byId.get(id)!;
      if (unit.mark?.emoji === g.emoji) byId.set(id, { ...unit, mark: null });
    }
  }
  return { groups: out, units: byId };
}
