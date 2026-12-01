import { DeviceTokenError, isCredentialRecoveryError, type DeviceRequestContext } from './deviceTokenCore';

export type OperationState =
  | 'preparing'
  | 'calling'
  | 'retryable'
  | 'persisting'
  | 'completed'
  | 'rejected'
  | 'uncertain'
  | 'expired';

export type OperationStatus = {
  operation_id: string;
  result_id: string | null;
  created_at: string;
  updated_at: string;
  expires_at: string | null;
  state: OperationState;
  retryable: boolean;
  requires_reconciliation: boolean;
};

export type OperationErrorDetail = {
  operation_id: string;
  state: OperationState;
  retryable: boolean;
};

export type RecoveryKind = 'ocr' | 'plan';

export type RecoveryRecord = {
  id: string;
  kind: RecoveryKind;
  startedAt: number;
  expiresAt: number;
  operationId: string | null;
  resultId: string | null;
  state: OperationState | null;
  errorCode: string | null;
  persistingAutoRetries: number;
  userRetries: number;
  consecutiveGetFailures: number;
  documentType?: string;
  documentIds?: Array<string | null>;
  unreadPages?: number[];
  acceptedPartial?: boolean;
  pageGroups?: number[][];
  fileUris?: string[];
  activePage?: number | null;
  deviceAuth?: DeviceRequestContext;
  /** 'calling' 상태 조회가 'retryable'로 끝난 뒤 자동으로 다시 보낸 횟수 (이전 기록에는 없음) */
  runningAutoResumes?: number;
};

export function recoveryAuth(record: RecoveryRecord): DeviceRequestContext {
  // Records from before token rollout must keep using their original identity.
  return record.deviceAuth === undefined ? { mode: 'legacy' } : record.deviceAuth;
}

// 서버 결과 보관 기간(RESULT_RETENTION_SECONDS, 30일)과 맞춘다.
export const RECOVERY_MAX_AGE_MS = 30 * 24 * 60 * 60 * 1000;
export const OPERATION_WAIT_MS = 90_000;
export const MAX_PERSISTING_AUTO_RETRIES = 1;
export const MAX_USER_RETRIES = 3;
export const MAX_RUNNING_AUTO_RESUMES = 1;
export const MAX_CONSECUTIVE_GET_FAILURES = 3;

export function nextPollDelayMs(completedPolls: number) {
  if (completedPolls === 0) return 2_000;
  if (completedPolls === 1) return 3_000;
  return 5_000;
}

export function isOperationErrorDetail(value: unknown): value is OperationErrorDetail {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
  const detail = value as Record<string, unknown>;
  return typeof detail.operation_id === 'string'
    && typeof detail.state === 'string'
    && typeof detail.retryable === 'boolean';
}

export function mayUserRetry(record: RecoveryRecord) {
  return record.state === 'retryable'
    && !isCredentialRecoveryError(record.errorCode ?? '')
    && record.userRetries < MAX_USER_RETRIES;
}

/**
 * 504 'calling' 뒤 상태 조회가 'retryable'로 끝나면, 서버는 끝난 해석을 저장하고 다시 시도를 열어 둔 상태다.
 * 같은 묶음을 다시 보내면 남은 문서만 해석하므로 사용자가 누르지 않아도 한 번은 자동으로 이어서 보낸다.
 */
export function mayAutoResumeAfterRunning(record: RecoveryRecord, status: OperationStatus) {
  return status.state === 'retryable'
    && status.retryable
    && (record.runningAutoResumes ?? 0) < MAX_RUNNING_AUTO_RESUMES;
}

export function mayAutoRecoverPersistence(record: RecoveryRecord) {
  return record.state === 'persisting'
    && !isCredentialRecoveryError(record.errorCode ?? '')
    && record.persistingAutoRetries < MAX_PERSISTING_AUTO_RETRIES;
}

export function isTerminalState(state: OperationState) {
  return state === 'completed' || state === 'rejected' || state === 'uncertain' || state === 'expired';
}

export function recoveryMessage(code: string, state?: OperationState | null) {
  if (isCredentialRecoveryError(code))
    return new DeviceTokenError(code as 'device_token_lost' | 'legacy_recovery_disabled' | 'legacy_recovery_unavailable').message;
  if (code === 'hospital_mismatch') return '병원별로 나누어 올려 주세요.';
  if (code === 'hospital_unconfirmed') return "같은 안내문의 다음 장이면 묶어서 올리고, 다른 안내문이면 한 장씩 올려 주세요.";
  if (code === 'analysis_expired' || code === 'analysis_result_missing' || state === 'expired')
    return '보관 기간이 지나 결과를 볼 수 없어요. 다시 촬영해 주세요.';
  if (code === 'analysis_outcome_unknown' || code === 'legacy_analysis_outcome_unknown' || state === 'uncertain')
    return '처리 결과를 확인할 수 없어요. 담당자에게 문의해 주세요.';
  if (state === 'retryable') return '처리가 중단됐어요. 이어서 처리해 주세요.';
  if (state === 'persisting') return '결과를 저장하고 있어요. 잠시만 기다려 주세요.';
  if (state === 'preparing' || state === 'calling' || code === 'analysis_in_progress')
    return '처리 중이에요. 잠시만 기다려 주세요.';
  return null;
}

export type PollOutcome =
  | { reason: 'status'; status: OperationStatus; completedPolls: number }
  | { reason: 'http'; error: unknown; completedPolls: number }
  | { reason: 'timeout' | 'network'; completedPolls: number };

export async function pollOperation(
  startedAt: number,
  load: () => Promise<OperationStatus>,
  options: {
    now?: () => number;
    wait?: (ms: number) => Promise<void>;
    shouldStop?: () => boolean;
    onStatus?: (status: OperationStatus) => void | Promise<void>;
  } = {},
): Promise<PollOutcome> {
  const now = options.now ?? Date.now;
  const wait = options.wait ?? (ms => new Promise(resolve => setTimeout(resolve, ms)));
  let completedPolls = 0;
  let consecutiveFailures = 0;
  while (!options.shouldStop?.() && now() - startedAt < OPERATION_WAIT_MS) {
    await wait(nextPollDelayMs(completedPolls));
    if (options.shouldStop?.() || now() - startedAt >= OPERATION_WAIT_MS) break;
    try {
      const status = await load();
      completedPolls++;
      consecutiveFailures = 0;
      await options.onStatus?.(status);
      if (!['preparing', 'calling'].includes(status.state)) return { reason: 'status', status, completedPolls };
    } catch (error) {
      if (error && typeof error === 'object' && 'code' in error
        && typeof error.code === 'string' && isCredentialRecoveryError(error.code))
        return { reason: 'http', error, completedPolls };
      if (error && typeof error === 'object' && 'status' in error && typeof error.status === 'number')
        return { reason: 'http', error, completedPolls };
      consecutiveFailures++;
      if (consecutiveFailures >= MAX_CONSECUTIVE_GET_FAILURES) return { reason: 'network', completedPolls };
    }
  }
  return { reason: 'timeout', completedPolls };
}
