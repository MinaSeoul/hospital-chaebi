import type { CaptureDependencies, CaptureResult } from './types';

export const MAX_SCAN_PAGES = 5;

export class CaptureError extends Error {
  cleanupFailures = 0;
  constructor(message: string) {
    super(message);
    this.name = 'CaptureError';
  }
}

export function createCaptureService(deps: CaptureDependencies) {
  let capturing = false;

  async function capture(maxPages = MAX_SCAN_PAGES, onPreparingPhotos?: () => void): Promise<CaptureResult> {
    if (capturing) throw new Error('이미 문서를 준비하고 있습니다.');
    if (!Number.isInteger(maxPages) || maxPages < 1 || maxPages > MAX_SCAN_PAGES) {
      throw new Error('한 번에 1~5장까지 스캔할 수 있습니다.');
    }
    capturing = true;
    let scanFiles: string[] = [];
    let failure: CaptureError | undefined;
    const result: CaptureResult = { status: 'failed', pages: [], failedPages: [], cleanupFailures: 0 };
    try {
      const availability = await deps.checkAvailability();
      if (!availability.available) throw new Error(availability.message);
      const scanned = await deps.scan(maxPages);
      scanFiles = scanned.images;
      if (scanned.status === 'cancel') {
        result.status = 'cancelled';
        return result;
      }
      if (!scanFiles.length) throw new Error('스캔된 페이지가 없습니다. 다시 시도해 주세요.');
      if (scanFiles.length > maxPages) throw new Error(`이번에는 ${maxPages}장까지 스캔해 주세요.`);
      onPreparingPhotos?.();
      for (const [index, uri] of scanFiles.entries()) {
        try {
          result.pages.push(await deps.prepareImage(uri));
        } catch {
          result.failedPages.push(index + 1);
        }
      }
      result.status = result.failedPages.length ? (result.pages.length ? 'partial' : 'failed') : 'completed';
      return result;
    } catch (error) {
      failure = new CaptureError(error instanceof Error ? error.message : '문서를 준비하지 못했습니다.');
      throw failure;
    } finally {
      const removed = await Promise.allSettled(scanFiles.map(async uri => deps.removeScanFile(uri)));
      result.cleanupFailures = removed.filter(item => item.status === 'rejected').length;
      if (failure) failure.cleanupFailures = result.cleanupFailures;
      capturing = false;
    }
  }

  return { capture, checkAvailability: deps.checkAvailability };
}
