import type { CaptureDependencies, CaptureResult, LocalOcrPage, NormalizedRect } from './types';

export const MAX_SCAN_PAGES = 5;

export class CaptureError extends Error {
  cleanupFailures = 0;

  constructor(message: string) {
    super(message);
    this.name = 'CaptureError';
  }
}

export function toPixelRect(box: NormalizedRect, width: number, height: number): NormalizedRect {
  if (![box.x, box.y, box.width, box.height, width, height].every(Number.isFinite)
      || box.width <= 0 || box.height <= 0 || width <= 0 || height <= 0) {
    throw new Error('올바른 이미지 크기와 영역이 필요합니다.');
  }
  const x = Math.floor(Math.max(0, Math.min(1, box.x)) * width);
  const y = Math.floor(Math.max(0, Math.min(1, box.y)) * height);
  const right = Math.ceil(Math.max(0, Math.min(1, box.x + box.width)) * width);
  const bottom = Math.ceil(Math.max(0, Math.min(1, box.y + box.height)) * height);
  return { x, y, width: Math.max(0, right - x), height: Math.max(0, bottom - y) };
}

export function createCaptureService(deps: CaptureDependencies) {
  let capturing = false;

  async function releasePages(pages: LocalOcrPage[]): Promise<number> {
    const results = await Promise.allSettled(
      pages.filter(page => page.origin === 'device').map(async page => deps.releasePage(page.pageId)),
    );
    return results.filter(result => result.status === 'rejected').length;
  }

  async function capture(): Promise<CaptureResult> {
    if (capturing) throw new Error('이미 문서를 처리하고 있습니다.');
    capturing = true;
    let scanFiles: string[] = [];
    const pages: LocalOcrPage[] = [];
    const failedPages: number[] = [];
    let failure: CaptureError | undefined;
    const result: CaptureResult = { status: 'failed', pages, failedPages, cleanupFailures: 0 };
    try {
      const availability = await deps.checkAvailability();
      if (!availability.available) throw new Error(availability.message);
      const scanned = await deps.scan();
      scanFiles = scanned.images;
      if (scanned.status === 'cancel') {
        result.status = 'cancelled';
      } else {
        if (!scanFiles.length) throw new Error('스캔된 페이지가 없습니다. 다시 촬영해 주세요.');
        if (scanFiles.length > MAX_SCAN_PAGES) {
          throw new Error(`한 번에 ${MAX_SCAN_PAGES}장까지 스캔해 주세요.`);
        }
        for (const [index, uri] of scanFiles.entries()) {
          try {
            pages.push({ ...await deps.recognize(uri), sourcePageNumber: index + 1 });
          } catch {
            failedPages.push(index + 1);
          }
        }
        result.status = failedPages.length ? (pages.length ? 'partial' : 'failed') : 'completed';
      }
      return result;
    } catch (error) {
      failure = new CaptureError(error instanceof Error ? error.message : '문서 촬영에 실패했습니다.');
      throw failure;
    } finally {
      const removed = await Promise.allSettled(scanFiles.map(async uri => deps.removeScanFile(uri)));
      result.cleanupFailures = removed.filter(item => item.status === 'rejected').length;
      if (failure) failure.cleanupFailures = result.cleanupFailures;
      capturing = false;
    }
  }

  return { capture, releasePages, checkAvailability: deps.checkAvailability };
}
