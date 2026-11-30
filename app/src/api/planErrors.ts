import type { ApiError } from '../types/visitPlan';

/** Malformed error bodies keep the existing HTTP-status fallback. */
export function readApiError(value: unknown): Partial<ApiError> {
    if (!value || typeof value !== 'object' || Array.isArray(value)) return {};
    const body = value as Record<string, unknown>;
    return {
        error_code: typeof body.error_code === 'string' && body.error_code.trim() ? body.error_code : undefined,
        message: typeof body.message === 'string' ? body.message : undefined,
        detail: body.detail,
    };
}

/** Guidance for the two known hospital errors; only for a 422 with a usable server message. */
export function hospitalMessage(status: number, code: string, serverMessage?: unknown): string | null {
    if (status !== 422 || typeof serverMessage !== 'string' || !serverMessage.trim()) return null;
    if (code === 'hospital_mismatch')
        return '서로 다른 병원의 안내문이 함께 있어요. 병원별로 나누어 보내 주세요.';
    if (code === 'hospital_unconfirmed')
        return "병원 이름을 확인하지 못했어요. 같은 안내문의 다음 장이면 묶어서 보내고, 다른 안내문이면 한 장씩 보내 주세요.";
    return null;
}

/** Existing status messages, with only the two known hospital errors specialized. */
export function friendlyMessage(status: number, code: string, serverMessage?: unknown): string {
    if (status === 401 || status === 403)
        return '앱 인증에 문제가 있어요. 관리자에게 알려 주세요.';
    if (status === 404)
        return code === 'not_found' ? '결과를 찾을 수 없어요.' : '서버가 아직 준비 중이에요.';
    if (status === 409)
        return '안내문을 처리 중이거나 확인이 필요해요. 잠시 후에도 같으면 담당자에게 알려 주세요.';
    if (status === 410)
        return '보관 기간이 지났거나 결과가 없어 열 수 없어요. 담당자에게 알려 주세요.';
    if (status === 422) {
        const hospital = hospitalMessage(status, code, serverMessage);
        if (hospital) return hospital;
        return code === 'http_422'
            ? '보낼 내용이 올바르지 않아요. 안내문을 확인해 주세요.'
            : '이전 분석 상태를 확인해야 해요. 같은 사진을 반복해서 보내지 말고 담당자에게 알려 주세요.';
    }
    if (status === 413)
        return '사진 파일이 너무 커요. 사진을 다시 찍어 주세요.';
    if (status === 415)
        return '보낼 수 없는 사진 형식이에요. 사진을 다시 찍어 주세요.';
    if (status === 502)
        return '안내문 글씨를 읽지 못했어요. 밝은 곳에서 다시 찍어 주세요.';
    if (status === 504)
        return '안내문을 읽는 데 시간이 너무 오래 걸렸어요. 잠시 후 다시 보내 주세요.';
    if (status >= 500)
        return '서버에 잠시 문제가 생겼어요. 잠시 후 다시 보내 주세요.';
    return '안내문을 보내지 못했어요. 다시 보내 주세요.';
}
