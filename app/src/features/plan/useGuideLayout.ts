import { useEffect, useMemo, useState } from 'react';

import { fetchGuideLayout, type GuideLayout } from '../../api/guideLayout';
import { guideGroups } from './guideGroups';
import type { InstructionView } from './viewModel';

/** 안내 목록을 상자 묶음으로. 처음에는 종류별로 보여 주고, AI 배치가 오면 그것으로 바꾼다. */
export function useGuideGroups(items: readonly InstructionView[]) {
  const request = useMemo(() => items.map((i) => ({
    id: i.id, category: i.category ?? 'other', text: i.text, condition: i.condition,
  })), [items]);
  const key = JSON.stringify(request);
  const [layout, setLayout] = useState<{ key: string; value: GuideLayout | null } | null>(null);

  useEffect(() => {
    let alive = true;
    fetchGuideLayout(request).then((value) => { if (alive) setLayout({ key, value }); });
    return () => { alive = false; };
  }, [key]);

  return useMemo(() => guideGroups(items, layout?.key === key ? layout.value : null), [items, layout, key]);
}
