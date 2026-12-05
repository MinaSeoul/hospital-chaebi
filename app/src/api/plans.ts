import { File } from 'expo-file-system';
import { fetch } from 'expo/fetch';
import { Platform } from 'react-native';
import { RequestTimeoutError, withTimeout } from '../utils/withTimeout';
import { DEFAULT_MOCK_ID, mockPlans } from '../mocks';
import type { ApiError, VisitPlan } from '../types/visitPlan';
import { friendlyMessage, hospitalMessage, readApiError } from './planErrors';
import { isOperationErrorDetail, recoveryMessage, type OperationStatus } from './requestRecovery';
import { documentImagePath } from '../features/plan/evidenceImage';
import { DocumentImageError, fetchDocumentImage } from './documentImages';
import { deviceRequestHeaders, newDeviceRequestContext } from './deviceToken';
import { DeviceTokenError, type DeviceRequestContext } from './deviceTokenCore';
import type { LinkCandidate, LinkResult } from '../features/plan/preparationLinks';
const API_BASE_URL = (process.env.EXPO_PUBLIC_API_BASE_URL ?? '').trim().replace(/\/+$/, '');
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
export async function prepareDeviceRequestContext(): Promise<DeviceRequestContext> {
    try { return await newDeviceRequestContext(); }
    catch {
        const error = new DeviceTokenError('device_token_unavailable');
        throw new PlanApiError(error.code, error.message);
    }
}
export async function getPlan(planId: string, auth?: DeviceRequestContext): Promise<VisitPlan> {
    if (USE_MOCK) {
        const plan = mockPlans[planId];
        if (!plan) {
            throw new PlanApiError('not_found', `목 데이터에 ${planId}가 없습니다.`);
        }
        return plan;
    }
    return request<VisitPlan>(`/api/plans/${encodeURIComponent(planId)}`, { method: 'GET' }, auth);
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
export function comparePreparationLinks(planId: string, candidates: LinkCandidate[], today: string, excluded: string[] = []): Promise<LinkResult> {
    return request<LinkResult>(`/api/plans/${encodeURIComponent(planId)}/links`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ candidates, today, excluded_keys: excluded }),
    });
}
async function request<T>(path: string, init: RequestInit, auth?: DeviceRequestContext): Promise<T> {
    try {
        const deviceHeaders = await deviceRequestHeaders(auth);
        return await withTimeout(async signal => {
            const res = await fetch(`${API_BASE_URL}${path}`, {
                ...init,
                headers: { ...(init.headers as Record<string, string>), 'X-API-Key': API_KEY, ...deviceHeaders },
                signal,
            });
            if (!res.ok) {
                if (auth?.mode === 'legacy' && [401, 404].includes(res.status)) {
                    const error = new DeviceTokenError('legacy_recovery_unavailable');
                    throw new PlanApiError(error.code, error.message, undefined, res.status, path);
                }
                let err: Partial<ApiError> = {};
                try { err = readApiError(await res.json()); } catch {}
                const code = res.status === 404 && init.method === 'POST' && !err.error_code
                    ? 'server_not_ready'
                    : (err.error_code ?? `http_${res.status}`);
                const state = isOperationErrorDetail(err.detail) ? err.detail.state : null;
                const message = Array.isArray(err.detail)
                    ? '보낸 내용이 올바르지 않아요. 사진과 입력 내용을 확인해 주세요.'
                    : hospitalMessage(res.status, code, err.message)
                        ?? recoveryMessage(code, state)
                        ?? err.message
                        ?? friendlyMessage(res.status, code, err.message);
                throw new PlanApiError(code, message, err.detail, res.status, path);
            }
            return (await res.json()) as T;
        }, REQUEST_TIMEOUT_MS);
    } catch (error) {
        if (error instanceof PlanApiError) throw error;
        if (error instanceof DeviceTokenError) throw new PlanApiError(error.code, error.message);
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
export function getDocumentOcr(documentId: string, auth?: DeviceRequestContext): Promise<DocumentOcrResult> {
    return request(`/api/documents/${encodeURIComponent(documentId)}`, { method: 'GET' }, auth);
}
export async function getDocumentImageSource(documentId: string, page: number, auth?: DeviceRequestContext) {
    const path = documentImagePath(documentId, page);
    if (USE_MOCK || !path) return null;
    return { uri: `${API_BASE_URL}${path}`, headers: { 'X-API-Key': API_KEY, ...await deviceRequestHeaders(auth) } };
}
export async function getDocumentImage(documentId: string, page: number, signal?: AbortSignal, auth?: DeviceRequestContext): Promise<string> {
    if (signal?.aborted) throw new DocumentImageError('cancelled');
    const source = await getDocumentImageSource(documentId, page, auth);
    if (!source) throw new DocumentImageError('unavailable');
    return fetchDocumentImage(source, fetch, signal);
}
export function getOperation(operationId: string, auth?: DeviceRequestContext): Promise<OperationStatus> {
    return request(`/api/operations/${encodeURIComponent(operationId)}`, { method: 'GET' }, auth);
}
export async function sendDocumentResult(files: RedactedPageFile[], documentType?: DocumentType, auth?: DeviceRequestContext): Promise<DocumentOcrResult> {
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
    return request<DocumentOcrResult>('/api/documents', { method: 'POST', body: form }, auth);
}
export async function sendDocument(files: RedactedPageFile[], documentType?: DocumentType, auth?: DeviceRequestContext): Promise<string> {
    return (await sendDocumentResult(files, documentType, auth)).document_id;
}
export async function createPlanFromDocuments(documentIds: string[], auth?: DeviceRequestContext,
    onRetention?: (retention: VisitPlan['retention']) => void): Promise<string> {
    const plan = await request<{
        plan_id?: string;
        document_id?: string;
        retention?: VisitPlan['retention'];
    }>('/api/plans', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ document_ids: documentIds }),
    }, auth);
    const planId = plan.plan_id ?? plan.document_id;
    if (!planId)
        throw new PlanApiError('bad_response', '서버 응답이 올바르지 않아요. 잠시 후 다시 보내 주세요.', plan);
    onRetention?.(plan.retention);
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
