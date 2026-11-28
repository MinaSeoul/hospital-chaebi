import { useMemo, useState } from 'react';

import { PLAIN_GUIDES_ENABLED, fetchPlainGuides, plainRequestItems, type PlainGuide } from '../../api/plainGuides';
import type { VisitPlan } from '../../types/visitPlan';

export type PlainStatus = 'off' | 'loading' | 'on' | 'error';

export function usePlainGuides(plan: VisitPlan | null | undefined, instructionIds: readonly string[]) {
  const [status, setStatus] = useState<PlainStatus>('off');
  const [guides, setGuides] = useState<ReadonlyMap<string, PlainGuide> | null>(null);
  const idKey = instructionIds.join('|');

  const items = useMemo(() => {
    if (!plan) return [];
    const wanted = new Set(instructionIds);
    return plainRequestItems(plan.instructions.filter((i) => wanted.has(i.instruction_id)), plan.events);
  }, [plan, idKey]);

  const available = PLAIN_GUIDES_ENABLED && items.length > 0;

  async function toggle() {
    if (status === 'loading') return;
    if (status === 'on') {
      setStatus('off');
      return;
    }
    setStatus('loading');
    try {
      setGuides(await fetchPlainGuides(items));
      setStatus('on');
    } catch {
      setStatus('error');
    }
  }

  return { available, status, guides: status === 'on' ? guides : null, toggle };
}
