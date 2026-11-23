/**
 * 결과를 불러오지 못했을 때의 오류를 쉬운 말로 바꾼다. (순수 계산)
 *
 * 서버는 오류를 error_code로 알려 준다. 문구는 HTTP 번호가 아니라 error_code로 정한다.
 * - 만료(410: analysis_expired, analysis_result_missing): 다시 불러도 소용없으므로 "다시 시도"를 숨기고 다시 찍도록 안내한다.
 * - 없음(404): 다시 불러도 소용없으므로 홈으로 안내한다.
 * - 저장 대기(503: result_persistence_pending): 잠시 뒤 다시 확인하면 된다.
 * - 그 밖: 지금까지처럼 다시 시도하게 한다.
 */
export type PlanErrorKind = 'expired' | 'missing' | 'saving' | 'retry';

export interface PlanErrorInfo {
  kind: PlanErrorKind;
  message: string;
}

const INFO: Record<PlanErrorKind, string> = {
  expired: '보관 기간이 지나 결과를 볼 수 없어요. 안내문을 다시 찍어 주세요.',
  missing: '결과를 찾을 수 없어요.',
  saving: '결과를 저장하는 중이에요. 잠시 뒤 다시 확인해 주세요.',
  retry: '결과를 불러오지 못했어요. 잠시 후 다시 시도해 주세요.',
};

const EXPIRED_CODES = new Set(['analysis_expired', 'analysis_result_missing']);
const MISSING_CODES = new Set(['not_found', 'http_404', 'operation_not_found']);
const SAVING_CODES = new Set(['result_persistence_pending']);

/** error_code(없으면 null) → 화면 문구와 종류 */
export function planErrorInfo(code: string | null): PlanErrorInfo {
  let kind: PlanErrorKind = 'retry';
  if (code && EXPIRED_CODES.has(code)) kind = 'expired';
  else if (code && MISSING_CODES.has(code)) kind = 'missing';
  else if (code && SAVING_CODES.has(code)) kind = 'saving';
  return { kind, message: INFO[kind] };
}

/** 이미 만들어진 문구에서 종류를 되찾는다. (화면 컴포넌트가 문구만 받기 때문) */
export function planErrorKindOf(message: string | null): PlanErrorKind {
  const found = (Object.keys(INFO) as PlanErrorKind[]).find((k) => INFO[k] === message);
  return found ?? 'retry';
}

export const NO_PLAN_ID_MESSAGE = INFO.missing;
