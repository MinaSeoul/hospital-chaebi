import type { GuideLayout, LayoutMark } from '../../api/guideLayoutCore';
import { categoryMark } from './categoryEmoji';
import type { InstructionView } from './viewModel';

export interface GuideGroup extends LayoutMark {
  key: string;
  title: string;
  items: { item: InstructionView; mark: LayoutMark }[];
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
        .map(({ item }) => ({ item, mark: layout.marks.get(item.id) ?? categoryMark(item.category) })),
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
    group.items.push({ item, mark: categoryMark(item.category) });
  }
  const rank = (g: GuideGroup) => {
    const r = CATEGORY_ORDER.indexOf(g.key);
    return r < 0 ? CATEGORY_ORDER.length : r;
  };
  return [...groups.values()].sort((a, b) => rank(a) - rank(b));
}
