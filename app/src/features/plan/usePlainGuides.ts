import { useEffect, useMemo, useRef, useState } from 'react';

import { PLAIN_GUIDES_ENABLED, fetchPlainGuides, plainRequestItems } from '../../api/plainGuides';
import type { VisitPlan } from '../../types/visitPlan';
import { PLAIN_OFF, createPlainToggle, type PlainState } from './plainToggle';
import { applyDateEdits } from './planEdits';
import { useDateEdits } from './planStore';

export function usePlainGuides(plan: VisitPlan | null | undefined, instructionIds: readonly string[]) {
  const [state, setState] = useState<PlainState>(PLAIN_OFF);
  const edits = useDateEdits();
  const idKey = instructionIds.join('|');

  const items = useMemo(() => {
    if (!plan) return [];
    const wanted = new Set(instructionIds);
    const current = applyDateEdits(plan, edits);
    return plainRequestItems(current.instructions.filter((i) => wanted.has(i.instruction_id)), current.events);
  }, [plan, idKey, edits]);

  const itemsRef = useRef(items);
  itemsRef.current = items;
  const toggle = useRef<ReturnType<typeof createPlainToggle> | null>(null);
  if (!toggle.current) toggle.current = createPlainToggle(() => fetchPlainGuides(itemsRef.current), setState);
  const requestKey = JSON.stringify([plan?.document_id, items]);
  useEffect(() => {
    toggle.current!.showOriginal();
    return () => toggle.current!.showOriginal();
  }, [requestKey]);

  const available = PLAIN_GUIDES_ENABLED && items.length > 0;

  return {
    available,
    status: state.status,
    guides: state.status === 'on' ? state.guides : null,
    showEasy: toggle.current.showEasy,
    showOriginal: toggle.current.showOriginal,
  };
}
