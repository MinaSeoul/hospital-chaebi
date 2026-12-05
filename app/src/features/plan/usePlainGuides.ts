import { useEffect, useMemo, useRef, useState } from 'react';

import { PLAIN_GUIDES_ENABLED, fetchPlainGuides, plainRequestItems, type PlainGuide } from '../../api/plainGuides';
import type { VisitPlan } from '../../types/visitPlan';
import { PLAIN_OFF, createPlainToggle, hasEasyDifference, type PlainState } from './plainToggle';
import { applyDateEdits } from './planEdits';
import { useDateEdits } from './planStore';

export function usePlainGuides(plan: VisitPlan | null | undefined, instructionIds: readonly string[]) {
  const [state, setState] = useState<PlainState>(PLAIN_OFF);
  const [prefetched, setPrefetched] = useState<{ key: string; guides: ReadonlyMap<string, PlainGuide> } | null>(null);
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
  const requestKey = JSON.stringify([plan?.document_id, items]);
  const keyRef = useRef(requestKey);
  keyRef.current = requestKey;
  // 화면을 열 때 미리 요청한 결과. 탭을 누르면 같은 요청을 다시 보내지 않고 이 결과를 기다린다.
  const pending = useRef<{ key: string; promise: Promise<ReadonlyMap<string, PlainGuide>> } | null>(null);
  const toggle = useRef<ReturnType<typeof createPlainToggle> | null>(null);
  if (!toggle.current) {
    toggle.current = createPlainToggle(() => {
      const current = pending.current;
      return current?.key === keyRef.current ? current.promise : fetchPlainGuides(itemsRef.current);
    }, setState);
  }

  const available = PLAIN_GUIDES_ENABLED && items.length > 0;

  useEffect(() => {
    toggle.current!.showOriginal();
    if (!available) {
      pending.current = null;
      return () => toggle.current!.showOriginal();
    }
    let alive = true;
    const promise = fetchPlainGuides(items);
    pending.current = { key: requestKey, promise };
    promise.then(
      (guides) => { if (alive) setPrefetched({ key: requestKey, guides }); },
      // 미리 받기에 실패하면 탭은 그대로 두고, 누를 때 다시 요청한다.
      () => { if (pending.current?.promise === promise) pending.current = null; },
    );
    return () => {
      alive = false;
      toggle.current!.showOriginal();
    };
  }, [requestKey, available]);

  // 미리 받은 쉬운 말이 모두 원문과 같으면 [쉬운 말] 탭을 보여 주지 않는다.
  const difference = hasEasyDifference(prefetched?.key === requestKey ? prefetched.guides : null);

  return {
    available: available && difference !== false,
    status: state.status,
    guides: state.status === 'on' ? state.guides : null,
    showEasy: toggle.current.showEasy,
    showOriginal: toggle.current.showOriginal,
  };
}
