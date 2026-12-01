import { useMemo, useRef, useState } from 'react';

import { PLAIN_GUIDES_ENABLED, fetchPlainGuides, plainRequestItems } from '../../api/plainGuides';
import type { VisitPlan } from '../../types/visitPlan';
import { PLAIN_OFF, createPlainToggle, type PlainState } from './plainToggle';

export function usePlainGuides(plan: VisitPlan | null | undefined, instructionIds: readonly string[]) {
  const [state, setState] = useState<PlainState>(PLAIN_OFF);
  const idKey = instructionIds.join('|');

  const items = useMemo(() => {
    if (!plan) return [];
    const wanted = new Set(instructionIds);
    return plainRequestItems(plan.instructions.filter((i) => wanted.has(i.instruction_id)), plan.events);
  }, [plan, idKey]);

  const itemsRef = useRef(items);
  itemsRef.current = items;
  const toggle = useRef<ReturnType<typeof createPlainToggle> | null>(null);
  if (!toggle.current) toggle.current = createPlainToggle(() => fetchPlainGuides(itemsRef.current), setState);

  const available = PLAIN_GUIDES_ENABLED && items.length > 0;

  return {
    available,
    status: state.status,
    guides: state.status === 'on' ? state.guides : null,
    showEasy: toggle.current.showEasy,
    showOriginal: toggle.current.showOriginal,
  };
}
