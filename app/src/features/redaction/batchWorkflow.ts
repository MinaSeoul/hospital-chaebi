import { canAutomaticallyCrop, fullImageQuad, type DocumentQuad } from '../documentCapture/documentGeometry';
export { canAutomaticallyCrop } from '../documentCapture/documentGeometry';
import type { LocalImage, NormalizedRect, OCRLine } from './types';

export const BATCH_PROTOCOL = 1;
export const validBatchId = (value: unknown): value is string =>
  typeof value === 'string' && /^[a-z0-9][a-z0-9_-]{0,63}$/.test(value);

export function parseBatchManifest(value: unknown): { version: 1; items: { id: string; file: string }[] } {
  const manifest = value as { version?: unknown; items?: unknown } | null;
  if (!manifest || manifest.version !== BATCH_PROTOCOL || !Array.isArray(manifest.items)
      || !manifest.items.length || manifest.items.length > 2000) throw new Error('Invalid batch manifest');
  const ids = new Set<string>();
  const items = manifest.items.map((item: unknown) => {
    const row = item as { id?: unknown; file?: unknown } | null;
    if (!row || !validBatchId(row.id) || ids.has(row.id) || typeof row.file !== 'string'
        || !new RegExp(`^${row.id}\\.(jpg|jpeg|png|heic|heif|webp)$`).test(row.file)) {
      throw new Error('Invalid batch item');
    }
    ids.add(row.id);
    return { id: row.id, file: row.file };
  });
  return { version: 1, items };
}

export type BatchResult = {
  status: 'needs_review';
  crop: 'corrected' | 'original_no_boundary' | 'original_uncertain_boundary';
  corners: DocumentQuad | null;
  detectedCorners: DocumentQuad | null;
  enhancement: 'color_whitening';
  orientation: LocalImage['orientation'] | null;
  width: number;
  height: number;
  textLines: number;
  privacyMasks: number;
  codeMasks: number;
  masks: { x: number; y: number; width: number; height: number; category: string }[];
  warnings: string[];
};

export class BatchStageError extends Error {
  constructor(public readonly stage: string) { super(stage); }
}

export function createBatchProcessor(deps: {
  prepare(uri: string): Promise<LocalImage>;
  detect(image: LocalImage): Promise<DocumentQuad | null>;
  correct(image: LocalImage, quad: DocumentQuad): Promise<LocalImage | null>;
  recognize(image: LocalImage): Promise<OCRLine[]>;
  codes(image: LocalImage): Promise<NormalizedRect[]>;
  privacy(pages: { lines: OCRLine[]; width: number; height: number }[]): NormalizedRect[][];
  save(image: LocalImage, masks: NormalizedRect[], target: string): Promise<{ width: number; height: number }>;
  remove(uri: string): Promise<void>;
}) {
  return async (uri: string, target: string): Promise<BatchResult> => {
    const owned = new Set<string>();
    let stage = 'prepare';
    let result: BatchResult | undefined;
    try {
      let image = await deps.prepare(uri);
      owned.add(image.uri);
      stage = 'scan';
      const detectedCorners = await deps.detect(image);
      const corners = detectedCorners && canAutomaticallyCrop(detectedCorners) ? detectedCorners : null;
      const corrected = await deps.correct(image, corners ?? fullImageQuad());
      if (!corrected) throw new Error('Correction cancelled');
      owned.add(corrected.uri);
      image = corrected;
      stage = 'ocr';
      const lines = await deps.recognize(image);
      stage = 'codes';
      const codes = await deps.codes(image);
      stage = 'privacy';
      // Each file is an independent case; patient values never cross file boundaries.
      const privacy = deps.privacy([{ lines, width: image.width, height: image.height }])[0];
      const masks = [...privacy, ...codes];
      stage = 'render';
      const size = await deps.save(image, masks, target);
      result = {
        status: 'needs_review', crop: corners ? 'corrected' : detectedCorners ? 'original_uncertain_boundary' : 'original_no_boundary',
        corners, detectedCorners, enhancement: 'color_whitening',
        orientation: image.orientation ?? null,
        ...size, textLines: lines.length, privacyMasks: privacy.length, codeMasks: codes.length,
        masks: masks.map(({ x, y, width, height, reason }) => ({ x, y, width, height, category: reason?.split(':')[0] ?? 'privacy' })),
        warnings: [...(!corners ? [detectedCorners ? 'boundary_too_small' : 'boundary_not_found'] : []),
          ...(image.orientation?.status === 'uncertain' ? ['orientation_uncertain'] : []), ...(!lines.length ? ['no_text'] : [])],
      };
      return result;
    } catch {
      throw new BatchStageError(stage);
    } finally {
      let failed = false;
      for (const file of owned) {
        try { await deps.remove(file); } catch { failed = true; }
      }
      if (failed && result) result.warnings.push('temporary_cleanup_failed');
    }
  };
}
