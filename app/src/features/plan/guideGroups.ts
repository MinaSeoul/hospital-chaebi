import type { GuideLayout, LayoutMark } from '../../api/guideLayoutCore';
import { categoryMark } from './categoryEmoji';
import type { InstructionView } from './viewModel';

/** 안내를 자른 조각. 자르지 않은 안내는 null */
export interface GuidePart {
  index: number;
  count: number;
  /** 원문에서 잘라 낸 글자 그대로 */
  text: string;
}

/** 상자 안의 한 줄 */
export interface GuideEntry {
  /** 화면·체크 기록에 쓰는 id. 여러 조각으로 자른 안내는 ‘안내id#번호’, 아니면 안내 id */
  key: string;
  item: InstructionView;
  part: GuidePart | null;
  /** 묶음 이모지와 다른 세부 이모지. 없으면 null */
  mark: LayoutMark | null;
  /** AI가 고른 키워드. AI 배치가 없으면 null(기존 강조 규칙을 쓴다) */
  keywords: string[] | null;
  /** 환자가 할 일이 없는 설명. 체크칸 없이 회색으로 보여 준다 */
  info: boolean;
  /** 병원에 가져갈 물건(준비물). 체크칸은 이 줄에만 둔다 */
  bring: boolean;
}

export interface GuideGroup extends LayoutMark {
  key: string;
  title: string;
  items: GuideEntry[];
}

const CATEGORY_ORDER = ['arrival', 'fasting', 'medication', 'bring', 'caution', 'care'];

/** 조각 체크 기록에 쓰는 id */
export function partKey(itemId: string, index: number): string {
  return `${itemId}#${index}`;
}

/**
 * 같은 묶음의 안내를 한 상자에 모은다. AI 배치가 있으면 그대로 쓰고(안내를 조각으로 잘라 다른 상자에 나눠 넣을 수 있다),
 * 없거나 지금 목록과 맞지 않으면 종류별로 묶는다. 상자 안의 순서는 원래 안내 순서를 지킨다.
 */
export function guideGroups(items: readonly InstructionView[], layout: GuideLayout | null): GuideGroup[] {
  const byId = new Map(items.map((item, index) => [item.id, { item, index }]));
  const units = layout ? [...layout.units.values()] : [];
  const covers = !!layout && items.every((i) => units.some((u) => u.itemId === i.id))
    && units.every((u) => byId.has(u.itemId));
  if (layout && covers) {
    return layout.groups.map((g, index) => ({
      key: `ai-${index}`,
      title: g.title,
      emoji: g.emoji,
      prohibited: g.prohibited,
      items: g.unitIds
        .map((id) => layout.units.get(id)!)
        .sort((a, b) => byId.get(a.itemId)!.index - byId.get(b.itemId)!.index || a.index - b.index)
        .map((unit) => {
          const split = unit.count > 1;
          return {
            key: split ? partKey(unit.itemId, unit.index) : unit.itemId,
            item: byId.get(unit.itemId)!.item,
            part: split ? { index: unit.index, count: unit.count, text: unit.text } : null,
            mark: unit.mark && unit.mark.emoji !== g.emoji ? unit.mark : null,
            keywords: unit.keywords,
            info: unit.info,
            bring: unit.bring,
          };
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
    // AI 배치가 없으면 ‘준비물’ 종류의 안내만 체크칸을 둔다.
    group.items.push({ key: item.id, item, part: null, mark: null, keywords: null, info: false, bring: item.category === 'bring' });
  }
  const rank = (g: GuideGroup) => {
    const r = CATEGORY_ORDER.indexOf(g.key);
    return r < 0 ? CATEGORY_ORDER.length : r;
  };
  return [...groups.values()].sort((a, b) => rank(a) - rank(b));
}
