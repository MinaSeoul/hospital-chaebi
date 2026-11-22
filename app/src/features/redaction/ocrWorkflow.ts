import type { LocalImage, OCRLine, RedactionMask } from './types';
import { LocalOcrError } from './ocrReader';
import { applyAutomaticMasks, claimPendingOcr, finishPageOcr, getImageSession, failAutomaticDetection } from './sessionStore';

export function createOcrProcessor(
  recognize: (image: LocalImage) => Promise<OCRLine[]>,
  detect: (pages: { lines: OCRLine[]; width: number; height: number }[]) => RedactionMask[][],
) {
  let active: Promise<void> | null = null;
  return function processPendingPages(): Promise<void> {
    if (active) return active;
    active = (async () => {
      let changed = false;
      for (let batch = claimPendingOcr(); batch.length; batch = claimPendingOcr()) {
        changed = true;
        for (const page of batch) {
          const current = getImageSession().pages.find(item => item.id === page.id);
          if (!current || current.ocrStatus !== 'processing') continue;
          try {
            const lines = await recognize(page.source);
            finishPageOcr(page.id, lines.length ? { status: 'succeeded', lines } : { status: 'empty' });
          } catch (error) {
            finishPageOcr(page.id, { status: 'failed', error: error instanceof LocalOcrError ? error.code : 'recognition' });
          }
        }
      }
      if (changed) {
        const pages = getImageSession().pages;
        try {
          const masks = detect(pages.map(page => ({ lines: page.ocrLines, width: page.source.width, height: page.source.height })));
          if (masks.length !== pages.length) throw new Error('Incomplete masking result');
          applyAutomaticMasks(new Map(pages.map((page, index) => [page.id, masks[index]])));
        } catch {
          failAutomaticDetection(pages.map(page => page.id));
        }
      }
    })().finally(() => { active = null; });
    return active;
  };
}
