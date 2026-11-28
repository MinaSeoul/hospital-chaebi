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
export async function getPlan(planId: string): Promise<VisitPlan> {
    if (USE_MOCK) {
        const plan = mockPlans[planId];
        if (!plan) {
            throw new PlanApiError('not_found', `목 데이터에 ${planId}가 없습니다.`);
        }
        return plan;
    }
    return request<VisitPlan>(`/api/plans/${encodeURIComponent(planId)}`, { method: 'GET' });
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
export function getDocumentImageSource(documentId: string, page: number) {
    const path = documentImagePath(documentId, page);
    if (USE_MOCK || !path) return null;
    return { uri: `${API_BASE_URL}${path}`, headers: { 'X-API-Key': API_KEY } };
}
export async function getDocumentImage(documentId: string, page: number, signal?: AbortSignal): Promise<string> {
    const source = getDocumentImageSource(documentId, page);
    if (!source) throw new DocumentImageError('unavailable');
    return fetchDocumentImage(source, fetch, signal);
}
export function getOperation(operationId: string): Promise<OperationStatus> {
    return request(`/api/operations/${encodeURIComponent(operationId)}`, { method: 'GET' });
}
export async function sendDocumentResult(files: RedactedPageFile[], documentType?: DocumentType): Promise<DocumentOcrResult> {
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
    return request<DocumentOcrResult>('/api/documents', { method: 'POST', body: form });
}
export async function sendDocument(files: RedactedPageFile[], documentType?: DocumentType): Promise<string> {
    return (await sendDocumentResult(files, documentType)).document_id;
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
