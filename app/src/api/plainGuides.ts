import { fetch } from 'expo/fetch';
import { RequestTimeoutError, withTimeout } from '../utils/withTimeout';
import { deviceRequestHeaders } from './deviceToken';
import {
  PlainGuideUnavailableError,
  createPlainGuideFetcher,
  type PlainRequestItem,
} from './plainGuideCore';

export {
  PlainGuideUnavailableError,
  canSimplify,
  plainRequestItems,
  planRequestItems,
  type PlainGuide,
  type PlainRequestItem,
} from './plainGuideCore';

const API_BASE_URL = (process.env.EXPO_PUBLIC_API_BASE_URL ?? '').trim().replace(/\/+$/, '');
const API_KEY = process.env.EXPO_PUBLIC_API_KEY ?? '';
const PLAIN_TIMEOUT_MS = 40000;

export const PLAIN_GUIDES_ENABLED = API_BASE_URL !== '' && process.env.EXPO_PUBLIC_USE_MOCK !== 'true';

async function send(items: PlainRequestItem[]): Promise<unknown> {
  if (!PLAIN_GUIDES_ENABLED) throw new PlainGuideUnavailableError('server_not_set');
  try {
    const deviceHeaders = await deviceRequestHeaders();
    return await withTimeout(async (signal) => {
      const res = await fetch(`${API_BASE_URL}/api/plain-guides`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-API-Key': API_KEY, ...deviceHeaders },
        body: JSON.stringify({ items }),
        signal,
      });
      if (!res.ok) {
        let code = `http_${res.status}`;
        try { code = ((await res.json()) as { error_code?: string }).error_code ?? code; } catch {}
        throw new PlainGuideUnavailableError(code);
      }
      return res.json();
    }, PLAIN_TIMEOUT_MS);
  } catch (error) {
    if (error instanceof PlainGuideUnavailableError) throw error;
    throw new PlainGuideUnavailableError(error instanceof RequestTimeoutError ? 'timeout' : 'network');
  }
}

export const { fetchPlainGuides, clear: clearPlainGuides } = createPlainGuideFetcher(send);
