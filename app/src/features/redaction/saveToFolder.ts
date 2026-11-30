import * as FileSystem from 'expo-file-system/legacy';
import { Platform } from 'react-native';
import { RequestTimeoutError, withTimeout } from '../../utils/withTimeout';
import { getRedactedFiles, type CapturedPage } from './sessionStore';
import { outputSize } from './redactImage';
const SAVE_URL = (process.env.EXPO_PUBLIC_REDACTED_SAVE_URL ?? '').replace(/\/$/, '');
const SAVE_TOKEN = process.env.EXPO_PUBLIC_REDACTED_SAVE_TOKEN ?? '';
const UPLOADER = (process.env.EXPO_PUBLIC_REDACTED_UPLOADER ?? '').toLowerCase().replace(/[^a-z0-9-]/g, '').slice(0, 20) || 'unknown';
export const isFolderSaveEnabled = __DEV__ && SAVE_URL !== '';
export const folderSaveTarget = SAVE_URL || null;
export class FolderSaveError extends Error {
    name = 'FolderSaveError';
}
function rejected(status: number, body: string) {
    return new FolderSaveError(`수신기가 거절했어요 (${status} ${body.slice(0, 120)})`);
}
function newBatchId(now = new Date()) {
    const pad = (n: number) => String(n).padStart(2, '0');
    const date = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}`;
    const time = `${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}`;
    const random = Math.random().toString(36).slice(2, 6).padEnd(4, '0');
    return `${date}-${time}-${random}`;
}
async function checkReceiver(timeoutMs = 5000) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
        const res = await fetch(`${SAVE_URL}/health`, { signal: controller.signal });
        if (!res.ok)
            throw rejected(res.status, await res.text());
    }
    catch (error) {
        if (error instanceof FolderSaveError)
            throw error;
        const reason = controller.signal.aborted ? `${timeoutMs / 1000}초 동안 응답 없음` : error instanceof Error ? error.message : String(error);
        throw new FolderSaveError(`${SAVE_URL} 에 연결하지 못했어요 (${reason})`);
    }
    finally {
        clearTimeout(timer);
    }
}
async function post(path: string, headers: Record<string, string>, body: { uri: string } | { json: unknown }) {
    try {
        await withTimeout(signal => postOnce(path, headers, body, signal), 30000);
    } catch (error) {
        if (error instanceof FolderSaveError) throw error;
        if (error instanceof RequestTimeoutError) throw new FolderSaveError('저장 서버가 응답하지 않아요. 연결을 확인한 뒤 다시 보내 주세요.');
        throw new FolderSaveError('저장 서버에 연결하지 못했어요. 연결을 확인한 뒤 다시 보내 주세요.');
    }
}
async function postOnce(path: string, headers: Record<string, string>, body: { uri: string } | { json: unknown }, signal: AbortSignal) {
    const url = `${SAVE_URL}${path}`;
    const allHeaders = { ...headers, ...(SAVE_TOKEN ? { 'X-Receiver-Token': SAVE_TOKEN } : {}) };
    if ('json' in body) {
        const res = await fetch(url, {
            method: 'POST', signal,
            headers: { ...allHeaders, 'Content-Type': 'application/json' },
            body: JSON.stringify(body.json),
        });
        if (!res.ok) throw rejected(res.status, await res.text());
        return;
    }
    if (Platform.OS === 'web') {
        const blob = await (await fetch(body.uri, { signal })).blob();
        const res = await fetch(url, { method: 'POST', signal, headers: { ...allHeaders, 'Content-Type': 'image/jpeg' }, body: blob });
        if (!res.ok) throw rejected(res.status, await res.text());
        return;
    }
    const task = FileSystem.createUploadTask(url, body.uri, {
        httpMethod: 'POST',
        uploadType: FileSystem.FileSystemUploadType.BINARY_CONTENT,
        headers: { ...allHeaders, 'Content-Type': 'image/jpeg' },
    });
    const cancel = () => { void task.cancelAsync().catch(() => {}); };
    signal.addEventListener('abort', cancel, { once: true });
    try {
        if (signal.aborted) throw new RequestTimeoutError();
        const res = await task.uploadAsync();
        if (!res) throw new FolderSaveError('사진 전송이 취소됐어요.');
        if (res.status !== 200) throw rejected(res.status, res.body);
    } finally {
        signal.removeEventListener('abort', cancel);
    }
}
export async function saveRedactedToFolder(pages: CapturedPage[]): Promise<string> {
    const files = getRedactedFiles(pages);
    await checkReceiver();
    const batchId = newBatchId();
    const headers = { 'X-Batch-Id': batchId, 'X-Uploader': UPLOADER };
    const total = pages.length;
    for (const [index, page] of pages.entries()) {
        await post('/redacted/page', { ...headers, 'X-Page': String(index + 1), 'X-Total': String(total) }, { uri: files[index] });
    }
    await post('/redacted/masks', headers, {
        json: {
            batch_id: batchId,
            uploader: UPLOADER,
            saved_at: new Date().toISOString(),
            pages: pages.map((page, index) => ({
                page: index + 1,
                file: `${batchId}_${UPLOADER}_p${index + 1}of${total}.jpg`,
                source_size: { width: page.source.width, height: page.source.height },
                output_size: outputSize(page.source),
                masks: page.masks.map((mask) => mask.kind === 'stroke'
                    ? { type: 'stroke', source: mask.source, x1: mask.x1, y1: mask.y1, x2: mask.x2, y2: mask.y2, via: mask.via, thickness: mask.thickness }
                    : { type: 'rect', source: mask.source, x: mask.x, y: mask.y, width: mask.width, height: mask.height }),
            })),
        },
    });
    return batchId;
}
