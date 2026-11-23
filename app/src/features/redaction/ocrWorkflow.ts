import type { LocalImage, OCRLine, RedactionMask, NormalizedRect } from './types';
import { LocalOcrError } from './ocrReader';
import { LocalBarcodeError } from './barcodeReader';
import { applyAutomaticMasks, claimPendingOcr, finishPageOcr, getImageSession, failAutomaticDetection,
  claimPendingBarcodes, finishPageBarcodes } from './sessionStore';

export function createOcrProcessor(
  recognize: (image: LocalImage) => Promise<OCRLine[]>,
  detect: (pages: { lines: OCRLine[]; width: number; height: number }[]) => RedactionMask[][],
  detectBarcodes: (image: LocalImage) => Promise<NormalizedRect[]>,
) {
  let active: Promise<void> | null = null;
  return function processPendingPages(): Promise<void> {
    if (active) return active;
    active = (async () => {
      let changed = false;
      const claim = () => [...new Map([...claimPendingOcr(), ...claimPendingBarcodes()].map(page => [page.id, page])).values()];
      for (let batch = claim(); batch.length; batch = claim()) {
        for (const page of batch) {
          if (getImageSession().pages.find(item => item.id === page.id)?.ocrStatus === 'processing') {
            changed = true;
            try {
              const lines = await recognize(page.source);
              finishPageOcr(page.id, lines.length ? { status: 'succeeded', lines } : { status: 'empty' });
            } catch (error) {
              finishPageOcr(page.id, { status: 'failed', error: error instanceof LocalOcrError ? error.code : 'recognition' });
            }
          }
          if (getImageSession().pages.find(item => item.id === page.id)?.barcodeStatus === 'processing') {
            try {
              finishPageBarcodes(page.id, { status: 'succeeded', masks: await detectBarcodes(page.source) });
            } catch (error) {
              finishPageBarcodes(page.id, { status: 'failed', error: error instanceof LocalBarcodeError ? error.code : 'detection' });
            }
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
