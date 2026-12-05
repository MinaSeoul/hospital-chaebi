import type { LayoutMark } from '../../api/guideLayoutCore';

/**
 * AI 배치를 받지 못했을 때 쓰는 종류별 기본 이모지. 내용에 맞는 이모지는 서버 AI가 고른다(api/guideLayout).
 * 금식은 🍚 위에 빨간 X를 겹쳐 그린다.
 */
const BY_CATEGORY: Record<string, LayoutMark> = {
  arrival: { emoji: '🏥', prohibited: false },
  fasting: { emoji: '🍚', prohibited: true },
  medication: { emoji: '💊', prohibited: false },
  bring: { emoji: '🎒', prohibited: false },
  caution: { emoji: '⚠️', prohibited: false },
  care: { emoji: '🏠', prohibited: false },
};

export function categoryMark(category: string | null | undefined): LayoutMark {
  return (category && BY_CATEGORY[category]) || { emoji: '📌', prohibited: false };
}
