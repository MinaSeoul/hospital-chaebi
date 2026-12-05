import type { GuideLayout, LayoutMark } from '../../api/guideLayoutCore';
import { categoryMark } from './categoryEmoji';
import type { InstructionView } from './viewModel';

export interface GuideEntry {
  item: InstructionView;
  /** 묶음 이모지와 다른 세부 이모지. 없으면 null */
  mark: LayoutMark | null;
  /** AI가 고른 키워드. AI 배치가 없으면 null(기존 강조 규칙을 쓴다) */
  keywords: string[] | null;
}

export interface GuideGroup extends LayoutMark {
  key: string;
  title: string;
  items: GuideEntry[];
}

const CATEGORY_ORDER = ['arrival', 'fasting', 'medication', 'bring', 'caution', 'care'];

/**
 * 같은 묶음의 안내를 한 상자에 모은다. AI 배치가 있으면 그대로 쓰고, 없거나 목록과 맞지 않으면 종류별로 묶는다.
 * 묶음 안의 순서는 원래 안내 순서를 지킨다.
 */
export function guideGroups(items: readonly InstructionView[], layout: GuideLayout | null): GuideGroup[] {
  const byId = new Map(items.map((item, index) => [item.id, { item, index }]));
  const covers = layout && layout.groups.reduce((n, g) => n + g.itemIds.length, 0) === items.length
    && layout.groups.every((g) => g.itemIds.every((id) => byId.has(id)));
  if (layout && covers) {
    return layout.groups.map((g, index) => ({
      key: `ai-${index}`,
      title: g.title,
      emoji: g.emoji,
      prohibited: g.prohibited,
      items: g.itemIds
        .map((id) => byId.get(id)!)
        .sort((a, b) => a.index - b.index)
        .map(({ item }) => {
          const found = layout.items.get(item.id);
          const mark = found?.mark && found.mark.emoji !== g.emoji ? found.mark : null;
          return { item, mark, keywords: found ? found.keywords : null };
        }),
    }));
  }
  const groups = new Map<string, GuideGroup>();
  for (const item of items) {
    const key = item.category ?? item.categoryLabel;
    let group = groups.get(key);
    if (!group) {
      group = { key, title: item.categoryLabel, ...categoryMark(item.category), items: [] };
      groups.set(key, group);
    }
    // 종류별로 묶을 때 세부 이모지는 제목 이모지와 같으므로 붙이지 않는다.
    group.items.push({ item, mark: null, keywords: null });
  }
  const rank = (g: GuideGroup) => {
    const r = CATEGORY_ORDER.indexOf(g.key);
    return r < 0 ? CATEGORY_ORDER.length : r;
  };
  return [...groups.values()].sort((a, b) => rank(a) - rank(b));
}
