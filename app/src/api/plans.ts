import { File } from 'expo-file-system';
import { fetch } from 'expo/fetch';
import { Platform } from 'react-native';
import { RequestTimeoutError, withTimeout } from '../utils/withTimeout';
import { DEFAULT_MOCK_ID, mockPlans } from '../mocks';
import type { ApiError, VisitPlan } from '../types/visitPlan';
import { isOperationErrorDetail, recoveryMessage, type OperationStatus } from './requestRecovery';
const API_BASE_URL = process.env.EXPO_PUBLIC_API_BASE_URL ?? '';
const API_KEY = process.env.EXPO_PUBLIC_API_KEY ?? '';
const USE_MOCK = process.env.EXPO_PUBLIC_USE_MOCK === 'true' || API_BASE_URL === '';
export class PlanApiError extends Error {
    constructor(
        public readonly code: string,
        message: string,
        public readonly detail?: unknown,
        public readonly status?: number,
        public readonly path?: string,
    ) {
        super(message);
        this.name = 'PlanApiError';
    }
}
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
        }
        catch {
        }
        throw new PlanApiError(err.error_code ?? `http_${res.status}`, err.message ?? '서버에서 결과를 가져오지 못했습니다.', err.detail, res.status, `/api/plans/${planId}`);
    }
    return (await res.json()) as VisitPlan;
}
export type RedactedPageFile = {
    uri: string;
    name: string;
    type: 'image/jpeg';
};
export type DocumentType = 'appointment' | 'exam';
const REQUEST_TIMEOUT_MS = 90000;
export const API_MOCK_MODE = USE_MOCK;
export const MOCK_PLAN_ID = DEFAULT_MOCK_ID;
function friendlyMessage(status: number): string {
    if (status === 401 || status === 403)
        return '앱 인증에 문제가 있어요. 관리자에게 알려 주세요.';
    if (status === 404)
        return '처리 정보를 찾을 수 없어요. 다시 시도하거나 담당자에게 문의해 주세요.';
    if (status === 409)
        return '처리 상태를 확인해 주세요.';
    if (status === 410)
        return '보관 기간이 지나 결과를 볼 수 없어요. 다시 촬영해 주세요.';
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
async function request<T>(path: string, init: RequestInit): Promise<T> {
    try {
        return await withTimeout(async signal => {
            const res = await fetch(`${API_BASE_URL}${path}`, {
                ...init,
                headers: { ...(init.headers as Record<string, string>), 'X-API-Key': API_KEY },
                signal,
            });
            if (!res.ok) {
                let err: Partial<ApiError> = {};
                try { err = (await res.json()) as Partial<ApiError>; } catch {}
                const code = res.status === 404 && init.method === 'POST' && !err.error_code
                    ? 'server_not_ready'
                    : (err.error_code ?? `http_${res.status}`);
                const state = isOperationErrorDetail(err.detail) ? err.detail.state : null;
                const message = Array.isArray(err.detail)
                    ? '보낸 내용이 올바르지 않아요. 사진과 입력 내용을 확인해 주세요.'
                    : recoveryMessage(code, state) ?? err.message ?? friendlyMessage(res.status);
                throw new PlanApiError(code, message, err.detail, res.status, path);
            }
            return (await res.json()) as T;
        }, REQUEST_TIMEOUT_MS);
    } catch (error) {
        if (error instanceof PlanApiError) throw error;
        if (error instanceof RequestTimeoutError) {
            throw new PlanApiError('timeout', '안내문을 읽는 데 시간이 너무 오래 걸렸어요. 잠시 후 다시 보내 주세요.');
        }
        throw new PlanApiError('network', '연결이 끊겼거나 서버 응답을 읽지 못했어요. 다시 보내 주세요.');
    }
}
export type DocumentOcrResult = {
    document_id: string;
    processing_status: 'succeeded' | 'partial' | 'failed';
    needs_review: boolean;
    pages: {
        page: number;
        processing_status: 'succeeded' | 'partial' | 'failed';
        ocr_input: {
            ocr: { model_id: string; text: string };
            quality: { needs_review: boolean };
        } | null;
        error: { code: string; message: string } | null;
    }[];
};
export function getDocumentOcr(documentId: string): Promise<DocumentOcrResult> {
    return request(`/api/documents/${encodeURIComponent(documentId)}`, { method: 'GET' });
}
export function getOperation(operationId: string): Promise<OperationStatus> {
    return request(`/api/operations/${encodeURIComponent(operationId)}`, { method: 'GET' });
}
export async function sendDocument(files: RedactedPageFile[], documentType?: DocumentType): Promise<string> {
    const form = new FormData();
    for (const file of files) {
        if (Platform.OS === 'web') {
            form.append('files', await (await fetch(file.uri)).blob(), file.name);
        }
        else {
            form.append('files', new File(file.uri));
        }
    }
    if (documentType)
        form.append('document_type', documentType);
    const evidence = await request<{
        document_id: string;
    }>('/api/documents', { method: 'POST', body: form });
    return evidence.document_id;
}
export async function createPlanFromDocuments(documentIds: string[]): Promise<string> {
    const plan = await request<{
        plan_id?: string;
        document_id?: string;
    }>('/api/plans', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ document_ids: documentIds }),
    });
    const planId = plan.plan_id ?? plan.document_id;
    if (!planId)
        throw new PlanApiError('bad_response', '서버 응답이 올바르지 않아요. 잠시 후 다시 보내 주세요.', plan);
    return planId;
}
export async function createPlan(documents: RedactedPageFile[][]): Promise<string> {
    if (USE_MOCK) {
        await new Promise((resolve) => setTimeout(resolve, 800));
        return DEFAULT_MOCK_ID;
    }
    const documentIds: string[] = [];
    for (const files of documents)
        documentIds.push(await sendDocument(files));
    return createPlanFromDocuments(documentIds);
}
