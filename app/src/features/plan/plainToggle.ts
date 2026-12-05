import type { PlainGuide } from '../../api/plainGuideCore';

export type PlainStatus = 'off' | 'loading' | 'on' | 'error';

export interface PlainState {
  status: PlainStatus;
  guides: ReadonlyMap<string, PlainGuide> | null;
}

export const PLAIN_OFF: PlainState = { status: 'off', guides: null };

/** 미리 받은 쉬운 말 중 원문과 실제로 다른 것이 하나라도 있는가. 아직 모르면 null. */
export function hasEasyDifference(guides: ReadonlyMap<string, PlainGuide> | null): boolean | null {
  return guides ? [...guides.values()].some((guide) => !!guide.plainText) : null;
}

export function createPlainToggle(
  load: () => Promise<ReadonlyMap<string, PlainGuide>>,
  publish: (state: PlainState) => void,
) {
  let state = PLAIN_OFF;
  let request = 0;

  const set = (next: PlainState) => {
    state = next;
    publish(next);
  };

  async function showEasy() {
    if (state.status === 'loading' || state.status === 'on') return;
    const mine = ++request;
    set({ status: 'loading', guides: null });
    try {
      const guides = await load();
      if (mine === request) set({ status: 'on', guides });
    } catch {
      if (mine === request) set({ status: 'error', guides: null });
    }
  }

  function showOriginal() {
    request += 1;
    if (state.status !== 'off') set(PLAIN_OFF);
  }

  return { showEasy, showOriginal, state: () => state };
}
