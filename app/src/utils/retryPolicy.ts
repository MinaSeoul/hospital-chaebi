export const RETRY_DELAY_MS = 30_000;
export const AUTOMATIC_ATTEMPTS = 3;

export function retryableError(error: unknown): boolean {
  const value = error as { code?: string; status?: number } | null;
  if ([400, 401, 403, 404, 410, 422].includes(value?.status ?? 0)) return false;
  if (['not_found', 'analysis_expired', 'unauthorized', 'forbidden', 'bad_response', 'server_not_ready'].includes(value?.code ?? '')) return false;
  return ['network', 'timeout', 'upstream_timeout', 'service_unavailable'].includes(value?.code ?? '') ||
    value?.status === 429 || (value?.status !== undefined && value.status >= 500);
}

export interface RetryFailure { attempts: number; nextTry: number; retryable: boolean }
export function retryDue(failure: RetryFailure, now: number, manual = false) {
  return failure.retryable && now >= failure.nextTry && (manual || failure.attempts < AUTOMATIC_ATTEMPTS);
}
