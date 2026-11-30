import type { LocalImage, OCRLine, RedactionMask, NormalizedRect } from './types';
import type { LocalOcrError } from './ocrReader';
import type { LocalBarcodeError } from './barcodeReader';

export const MAX_PAGES = 5;
export type OcrStatus = 'pending' | 'processing' | 'succeeded' | 'empty' | 'failed';
export type CapturedPage = {
  id: string;
  continuesPrevious?: boolean;
  source: LocalImage;
  ocrStatus: OcrStatus;
  ocrError: LocalOcrError['code'] | null;
  ocrLines: OCRLine[];
  barcodeStatus: Exclude<OcrStatus, 'empty'>;
  barcodeError: LocalBarcodeError['code'] | null;
  barcodeMasks: NormalizedRect[];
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
export type BarcodeOutcome =
  | { status: 'succeeded'; masks: NormalizedRect[] }
  | { status: 'failed'; error: LocalBarcodeError['code'] };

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
    barcodeStatus: 'pending', barcodeError: null, barcodeMasks: [],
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
export function acceptPreparedImage(expectedUri: string, image: LocalImage) {
  if (session.pending?.image.uri !== expectedUri || session.pages.length >= MAX_PAGES) return false;
  publish({ ...session, pending: null, pages: [...session.pages, newPage(image)] });
  return true;
}
export function setContinuation(id: string, continuesPrevious: boolean) {
  publish({ ...session, pages: session.pages.map((page, index) =>
    index > 0 && page.id === id ? { ...page, continuesPrevious } : page) });
}

export function documentPageGroups(pages: readonly Pick<CapturedPage, 'continuesPrevious'>[]): number[][] {
  const groups: number[][] = [];
  pages.forEach((page, index) => {
    if (!index || !page.continuesPrevious) groups.push([]);
    groups[groups.length - 1].push(index);
  });
  return groups;
}

export function replacePage(id: string, image: LocalImage) {
  const previous = session.pages.find(page => page.id === id);
  if (!previous) return null;
  const replacement = { ...newPage(image), continuesPrevious: previous.continuesPrevious };
  publish({ ...session, pages: session.pages.map(page => page.id === id ? replacement : page) });
  return previous;
}

export function removePage(id: string) {
  const page = session.pages.find(page => page.id === id);
  const next = session.pages.filter(item => item.id !== id);
  const index = session.pages.findIndex(item => item.id === id);
  if (index >= 0 && next[index] && !page?.continuesPrevious) {
    next[index] = { ...next[index], continuesPrevious: false };
  }
  publish({ ...session, pages: next });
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
export function claimPendingBarcodes() {
  const pending = session.pages.filter(page => page.barcodeStatus === 'pending');
  if (pending.length) {
    const ids = new Set(pending.map(page => page.id));
    publish({ ...session, pages: session.pages.map(page => ids.has(page.id) ? { ...page, barcodeStatus: 'processing' } : page) });
  }
  return pending;
}
export function finishPageBarcodes(id: string, outcome: BarcodeOutcome) {
  publish({ ...session, pages: session.pages.map(page => {
    if (page.id !== id || page.barcodeStatus !== 'processing') return page;
    if (outcome.status === 'failed') {
      return { ...page, barcodeStatus: 'failed', barcodeError: outcome.error, manualReviewConfirmed: false };
    }
    const previousIds = new Set(page.barcodeMasks.map(mask => mask.id));
    const visibleIds = new Set(page.masks.map(mask => mask.id));
    const dismissed = new Set(page.barcodeMasks.filter(mask => page.masksEdited && !visibleIds.has(mask.id)).map(mask => mask.id));
    const masks = [...page.masks.filter(mask => !previousIds.has(mask.id)), ...outcome.masks.filter(mask => !dismissed.has(mask.id))];
    const changed = JSON.stringify(masks) !== JSON.stringify(page.masks);
    return { ...page, barcodeStatus: 'succeeded', barcodeError: null, barcodeMasks: outcome.masks, masks,
      maskRevision: page.maskRevision + (changed ? 1 : 0), manualReviewConfirmed: false };
  }) });
}
export function applyAutomaticMasks(masks: Map<string, RedactionMask[]>) {
  publish({ ...session, pages: session.pages.map(page => {
    const automatic = masks.get(page.id);
    if (!automatic || page.ocrStatus !== 'succeeded' || page.masksEdited) return page;
    return { ...page, masks: [...automatic, ...page.barcodeMasks], maskRevision: page.maskRevision + 1 };
  }) });
}
export function retryPageOcr(id: string) {
  publish({ ...session, pages: session.pages.map(page => page.id === id && ['failed', 'empty'].includes(page.ocrStatus)
    ? { ...page, ocrStatus: 'pending', ocrError: null, manualReviewConfirmed: false } : page) });
}
export function retryPageBarcodes(id: string) {
  publish({ ...session, pages: session.pages.map(page => page.id === id && page.barcodeStatus === 'failed'
    ? { ...page, barcodeStatus: 'pending', barcodeError: null, manualReviewConfirmed: false } : page) });
}
export function setPageMasks(id: string, masks: RedactionMask[]) {
  publish({ ...session, pages: session.pages.map(page => page.id === id
    ? { ...page, masks, masksEdited: true, maskRevision: page.maskRevision + 1, manualReviewConfirmed: false } : page) });
}
export function confirmManualReview(id: string) {
  publish({ ...session, pages: session.pages.map(page => page.id === id && !isPageProcessing(page) && needsManualReview(page)
    ? { ...page, manualReviewConfirmed: true } : page) });
}
export function isPageProcessing(page: CapturedPage) {
  return [page.ocrStatus, page.barcodeStatus].some(status => status === 'pending' || status === 'processing');
}
export function needsManualReview(page: CapturedPage) {
  return ['empty', 'failed'].includes(page.ocrStatus) || page.barcodeStatus === 'failed';
}
export function canFinalizePage(page: CapturedPage) {
  return !isPageProcessing(page) && (!needsManualReview(page) || page.manualReviewConfirmed);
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
