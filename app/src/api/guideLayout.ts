import { fetch } from 'expo/fetch';
import { withTimeout } from '../utils/withTimeout';
import { deviceRequestHeaders } from './deviceToken';
import { parseGuideLayout, type GuideLayout, type LayoutRequestItem } from './guideLayoutCore';

export type { GuideLayout, LayoutGroup, LayoutMark, LayoutRequestItem, LayoutUnit } from './guideLayoutCore';

const API_BASE_URL = (process.env.EXPO_PUBLIC_API_BASE_URL ?? '').trim().replace(/\/+$/, '');
const API_KEY = process.env.EXPO_PUBLIC_API_KEY ?? '';
// 조각 글자까지 받아야 해서 쉬운 말보다 오래 걸릴 수 있다. 그동안은 종류별 묶음을 보여 준다.
const LAYOUT_TIMEOUT_MS = 60000;
const MAX_ITEMS = 40;

export const GUIDE_LAYOUT_ENABLED = API_BASE_URL !== '' && process.env.EXPO_PUBLIC_USE_MOCK !== 'true';

// 같은 안내 목록은 앱을 쓰는 동안 한 번만 묻는다.
const memo = new Map<string, Promise<GuideLayout | null>>();

/** 서버 AI에게 자를 곳·묶음·제목·이모지·키워드를 묻는다. 실패하면 null(화면은 종류별 묶음으로 보여 준다). */
export function fetchGuideLayout(items: LayoutRequestItem[]): Promise<GuideLayout | null> {
  if (!GUIDE_LAYOUT_ENABLED || items.length === 0 || items.length > MAX_ITEMS) return Promise.resolve(null);
  const key = JSON.stringify(items);
  const known = memo.get(key);
  if (known) return known;
  const promise = (async () => {
    try {
      const deviceHeaders = await deviceRequestHeaders();
      const raw = await withTimeout(async (signal) => {
        const res = await fetch(`${API_BASE_URL}/api/guide-layout`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-API-Key': API_KEY, ...deviceHeaders },
          body: JSON.stringify({ items }),
          signal,
        });
        return res.ok ? res.json() : null;
      }, LAYOUT_TIMEOUT_MS);
      return parseGuideLayout(raw, items);
    } catch {
      return null;
    }
  })();
  memo.set(key, promise);
  // 실패한 요청은 기억하지 않아 다음에 다시 묻는다.
  promise.then((layout) => { if (!layout) memo.delete(key); });
  return promise;
}
