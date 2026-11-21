import { mockPlans } from '../mocks';
import type { ApiError, VisitPlan } from '../types/visitPlan';

/**
 * 앱은 Azure 키를 갖지 않고 공통 서버만 호출한다.
 * 서버 주소와 앱→서버 인증 키(X-API-Key)는 환경변수로 받는다. (app/.env.example 참고)
 * EXPO_PUBLIC_ 값은 앱 번들에 포함되므로 Azure 키를 넣지 않는다.
 */
const API_BASE_URL = process.env.EXPO_PUBLIC_API_BASE_URL ?? '';
const API_KEY = process.env.EXPO_PUBLIC_API_KEY ?? '';
/** 서버 주소가 없거나 EXPO_PUBLIC_USE_MOCK=true 이면 목 데이터를 사용한다. */
const USE_MOCK = process.env.EXPO_PUBLIC_USE_MOCK === 'true' || API_BASE_URL === '';

export class PlanApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly detail?: unknown,
  ) {
    super(message);
    this.name = 'PlanApiError';
  }
}

/**
 * 분석 결과 조회. 화면은 이 함수만 호출한다.
 * 실제 서버 응답 형식이 확정되면 이 파일만 수정한다.
 * (서버 기본안: GET /api/plans/{plan_id})
 */
export async function getPlan(planId: string): Promise<VisitPlan> {
  if (USE_MOCK) {
    const plan = mockPlans[planId];
    if (!plan) {
      throw new PlanApiError('not_found', `목 데이터에 ${planId}가 없습니다.`);
    }
    return plan;
  }

  const res = await fetch(`${API_BASE_URL}/api/plans/${encodeURIComponent(planId)}`, {
    headers: { 'X-API-Key': API_KEY },
  });

  if (!res.ok) {
    let err: Partial<ApiError> = {};
    try {
      err = (await res.json()) as Partial<ApiError>;
    } catch {
      // 본문이 JSON이 아니면 상태 코드만 사용한다.
    }
    throw new PlanApiError(
      err.error_code ?? `http_${res.status}`,
      err.message ?? '서버에서 결과를 가져오지 못했습니다.',
      err.detail,
    );
  }

  return (await res.json()) as VisitPlan;
}
