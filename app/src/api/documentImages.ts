import { readApiError } from './planErrors';
import { DeviceTokenError, isCredentialRecoveryError } from './deviceTokenCore';

type ImageErrorCode = 'missing' | 'expired' | 'unauthorized' | 'unavailable' | 'network' | 'timeout' | 'invalid' | 'cancelled';

export class DocumentImageError extends Error {
  constructor(public readonly code: ImageErrorCode) {
    super(code);
    this.name = 'DocumentImageError';
  }
}

export function documentImageMessage(error: unknown): { message: string; retryable: boolean } {
  if (error instanceof DeviceTokenError)
    return { message: error.message, retryable: !isCredentialRecoveryError(error.code) };
  const code = error instanceof DocumentImageError ? error.code : 'network';
  switch (code) {
    case 'missing': return { message: '이 안내문의 사진이 없어요. 아래 원문 문장을 확인해 주세요.', retryable: false };
    case 'expired': return { message: '사진 보관 기간이 지나 열 수 없어요. 아래 원문 문장은 계속 볼 수 있어요.', retryable: false };
    case 'unauthorized': return { message: '이 사진을 볼 수 있는 권한을 확인하지 못했어요. 앱 관리자에게 알려 주세요.', retryable: false };
    case 'unavailable': return { message: '지금은 사진을 볼 수 없어요. 아래 원문 문장을 확인해 주세요.', retryable: false };
    case 'timeout': return { message: '사진을 불러오는 데 시간이 걸려요. 잠시 후 다시 시도해 주세요.', retryable: true };
    case 'invalid': return { message: '사진을 표시하지 못했어요. 다시 불러와 주세요.', retryable: true };
    default: return { message: '사진을 불러오지 못했어요. 인터넷 연결을 확인하고 다시 시도해 주세요.', retryable: true };
  }
}

const MAX_IMAGE_BYTES = 20 * 1024 * 1024;

function imageDataUri(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  if (bytes.length < 3 || bytes.length > MAX_IMAGE_BYTES || bytes[0] !== 255 || bytes[1] !== 216 || bytes[2] !== 255) {
    throw new DocumentImageError('invalid');
  }
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
  const chunks: string[] = [];
  for (let offset = 0; offset < bytes.length; offset += 12288) {
    let chunk = '';
    for (let i = offset; i < Math.min(offset + 12288, bytes.length); i += 3) {
      const value = (bytes[i] << 16) | ((bytes[i + 1] ?? 0) << 8) | (bytes[i + 2] ?? 0);
      chunk += alphabet[(value >>> 18) & 63] + alphabet[(value >>> 12) & 63] +
        (i + 1 < bytes.length ? alphabet[(value >>> 6) & 63] : '=') + (i + 2 < bytes.length ? alphabet[value & 63] : '=');
    }
    chunks.push(chunk);
  }
  return `data:image/jpeg;base64,${chunks.join('')}`;
}

/** 상태 코드와 본문을 한 번만 읽고 사진은 화면 수명 동안 메모리에 둔다. */
export async function fetchDocumentImage(
  source: { uri: string; headers: Record<string, string> },
  fetcher: typeof globalThis.fetch,
  signal?: AbortSignal,
  timeoutMs = 15000,
): Promise<string> {
  if (signal?.aborted) throw new DocumentImageError('cancelled');
  const controller = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  let cancel = () => {};
  const interrupted = new Promise<never>((_, reject) => {
    cancel = () => { reject(new DocumentImageError('cancelled')); controller.abort(); };
    signal?.addEventListener('abort', cancel, { once: true });
    timer = setTimeout(() => { reject(new DocumentImageError('timeout')); controller.abort(); }, timeoutMs);
  });
  try {
    const read = async () => {
      const response = await fetcher(source.uri, { headers: source.headers, signal: controller.signal, cache: 'no-store' });
      if (!response.ok) {
        let code: string | undefined;
        try { code = readApiError(await response.json()).error_code; } catch {}
        if (response.status === 401 || response.status === 403) throw new DocumentImageError('unauthorized');
        if (response.status === 410 || code === 'analysis_expired') throw new DocumentImageError('expired');
        if (response.status === 404 || code === 'analysis_result_missing') throw new DocumentImageError('missing');
        throw new DocumentImageError('network');
      }
      if (response.headers.get('content-type')?.split(';')[0].trim() !== 'image/jpeg' ||
          Number(response.headers.get('content-length')) > MAX_IMAGE_BYTES) throw new DocumentImageError('invalid');
      return imageDataUri(await response.arrayBuffer());
    };
    return await Promise.race([read(), interrupted]);
  } catch (error) {
    if (error instanceof DocumentImageError) throw error;
    throw new DocumentImageError('network');
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', cancel);
  }
}
