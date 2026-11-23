import type { LocalImage, OCRLine, RedactionMask } from './types';
import type { LocalOcrError } from './ocrReader';

export const MAX_PAGES = 5;
export type OcrStatus = 'pending' | 'processing' | 'succeeded' | 'empty' | 'failed';
export type CapturedPage = {
  id: string;
  source: LocalImage;
  ocrStatus: OcrStatus;
  ocrError: LocalOcrError['code'] | null;
  ocrLines: OCRLine[];
  masks: RedactionMask[];
  masksEdited: boolean;
  maskRevision: number;
  manualReviewConfirmed: boolean;
  previewUri: string | null;
  previewRevision: number | null;
};
type ImageSession = { pending: { image: LocalImage } | null; pages: CapturedPage[]; notice: string | null };
export type OcrOutcome =
  | { status: 'succeeded'; lines: OCRLine[] }
  | { status: 'empty' }
  | { status: 'failed'; error: LocalOcrError['code'] };

let session: ImageSession = { pending: null, pages: [], notice: null };
let sequence = 0;
let sessionGeneration = 0;
export function getSessionGeneration() { return sessionGeneration; }
const listeners = new Set<() => void>();
function publish(next: ImageSession) { session = next; listeners.forEach(listener => listener()); }
export function subscribeImageSession(listener: () => void) { listeners.add(listener); return () => { listeners.delete(listener); }; }
export function getImageSession() { return session; }
export function setPendingImage(pending: ImageSession['pending']) { publish({ ...session, pending }); }
function newPage(source: LocalImage): CapturedPage {
  return { id: `page-${Date.now()}-${++sequence}`, source, ocrStatus: 'pending', ocrError: null,
    ocrLines: [], masks: [], masksEdited: false, maskRevision: 0, manualReviewConfirmed: false, previewUri: null, previewRevision: null };
}
export function addImages(images: LocalImage[]) {
  if (session.pages.length + images.length > MAX_PAGES) return false;
  publish({ ...session, pages: [...session.pages, ...images.map(newPage)] });
  return true;
}
export function acceptPendingImage() {
  if (!session.pending || session.pages.length >= MAX_PAGES) return false;
  publish({ ...session, pending: null, pages: [...session.pages, newPage(session.pending.image)] });
  return true;
}
export function removePage(id: string) {
  const page = session.pages.find(page => page.id === id);
  publish({ ...session, pages: session.pages.filter(page => page.id !== id) });
  return page;
}
export function claimPendingOcr() {
  const pending = session.pages.filter(page => page.ocrStatus === 'pending');
  if (pending.length) {
    const ids = new Set(pending.map(page => page.id));
    publish({ ...session, pages: session.pages.map(page => ids.has(page.id) ? { ...page, ocrStatus: 'processing' } : page) });
  }
  return pending;
}
export function finishPageOcr(id: string, outcome: OcrOutcome) {
  publish({ ...session, pages: session.pages.map(page => {
    if (page.id !== id || page.ocrStatus !== 'processing') return page;
    return { ...page, ocrStatus: outcome.status, ocrLines: outcome.status === 'succeeded' ? outcome.lines : [],
      ocrError: outcome.status === 'failed' ? outcome.error : null, manualReviewConfirmed: false };
  }) });
}
export function applyAutomaticMasks(masks: Map<string, RedactionMask[]>) {
  publish({ ...session, pages: session.pages.map(page => {
    const automatic = masks.get(page.id);
    if (!automatic || page.ocrStatus !== 'succeeded' || page.masksEdited) return page;
    return { ...page, masks: automatic, maskRevision: page.maskRevision + 1 };
  }) });
}
export function retryPageOcr(id: string) {
  publish({ ...session, pages: session.pages.map(page => page.id === id && ['failed', 'empty'].includes(page.ocrStatus)
    ? { ...page, ocrStatus: 'pending', ocrError: null, manualReviewConfirmed: false } : page) });
}
export function setPageMasks(id: string, masks: RedactionMask[]) {
  publish({ ...session, pages: session.pages.map(page => page.id === id
    ? { ...page, masks, masksEdited: true, maskRevision: page.maskRevision + 1, manualReviewConfirmed: false } : page) });
}
export function confirmManualReview(id: string) {
  publish({ ...session, pages: session.pages.map(page => page.id === id && ['empty', 'failed'].includes(page.ocrStatus)
    ? { ...page, manualReviewConfirmed: true } : page) });
}
export function canFinalizePage(page: CapturedPage) {
  return page.ocrStatus === 'succeeded' || (['empty', 'failed'].includes(page.ocrStatus) && page.manualReviewConfirmed);
}
export function canFinalizePages(pages: CapturedPage[]) { return pages.length > 0 && pages.every(canFinalizePage); }
export function setPagePreview(id: string, previewUri: string | null, expectedRevision?: number) {
  const page = session.pages.find(page => page.id === id);
  if (!page || (expectedRevision !== undefined && (page.maskRevision !== expectedRevision || !canFinalizePage(page)))) return false;
  publish({ ...session, pages: session.pages.map(item => item.id === id ? { ...item, previewUri, previewRevision: previewUri ? item.maskRevision : null } : item) });
  return true;
}
export function clearPreviews() {
  const uris = session.pages.map(page => page.previewUri);
  publish({ ...session, pages: session.pages.map(page => ({ ...page, previewUri: null, previewRevision: null })) });
  return uris;
}
export function getRedactedFiles(pages: CapturedPage[]) {
  if (!canFinalizePages(pages) || pages.some(page => !page.previewUri || page.previewUri === page.source.uri || page.previewRevision !== page.maskRevision)) {
    throw new Error('모든 페이지의 가림 결과를 확인해 주세요.');
  }
  return pages.map(page => page.previewUri!);
}
export function setSessionNotice(notice: string | null) { publish({ ...session, notice }); }
export function clearImageSession() { sessionGeneration++; publish({ pending: null, pages: [], notice: null }); }

export function failAutomaticDetection(ids: string[]) {
  const failed = new Set(ids);
  publish({ ...session, pages: session.pages.map(page => failed.has(page.id) && page.ocrStatus === 'succeeded'
    ? { ...page, ocrStatus: 'failed', ocrError: 'recognition', manualReviewConfirmed: false } : page) });
}
