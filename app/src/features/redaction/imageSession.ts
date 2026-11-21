import { useSyncExternalStore } from 'react';
import type { LocalImage, OCRLine, RedactionMask } from './types';
export const MAX_PAGES = 5;
export type CapturedPage = {
    id: string;
    source: LocalImage;
    ocrLines: OCRLine[] | null;
    masks: RedactionMask[];
    previewUri: string | null;
};
type ImageSession = {
    pending: {
        image: LocalImage;
        from: 'camera' | 'library';
    } | null;
    pages: CapturedPage[];
    notice: string | null;
};
const emptySession: ImageSession = { pending: null, pages: [], notice: null };
let session: ImageSession = emptySession;
const listeners = new Set<() => void>();
function publish(next: ImageSession) {
    session = next;
    listeners.forEach((listener) => listener());
}
function updatePage(id: string, patch: Partial<CapturedPage>) {
    publish({ ...session, pages: session.pages.map((page) => (page.id === id ? { ...page, ...patch } : page)) });
}
export function useImageSession() {
    return useSyncExternalStore((listener) => {
        listeners.add(listener);
        return () => listeners.delete(listener);
    }, () => session, () => session);
}
export function getImageSession() {
    return session;
}
export function setPendingImage(pending: ImageSession['pending']) {
    publish({ ...session, pending });
}
export function acceptPendingImage() {
    if (!session.pending)
        return;
    const page: CapturedPage = {
        id: `page-${Date.now()}`,
        source: session.pending.image,
        ocrLines: null,
        masks: [],
        previewUri: null,
    };
    publish({ ...session, pending: null, pages: [...session.pages, page] });
}
export function removePage(id: string) {
    publish({ ...session, pages: session.pages.filter((page) => page.id !== id) });
}
export function setPageOcr(id: string, ocrLines: OCRLine[], masks: RedactionMask[]) {
    updatePage(id, { ocrLines, masks });
}
export function setPageMasks(id: string, masks: RedactionMask[]) {
    updatePage(id, { masks });
}
export function setPagePreview(id: string, previewUri: string | null) {
    updatePage(id, { previewUri });
}
export function setSessionNotice(notice: string | null) {
    publish({ ...session, notice });
}
export function clearImageSession() {
    publish(emptySession);
}
