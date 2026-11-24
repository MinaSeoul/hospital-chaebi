import type { LocalImage, NormalizedRect } from './types';

export class LocalBarcodeError extends Error {
  constructor(public readonly code: 'module' | 'image' | 'detection') {
    super(code);
    this.name = 'LocalBarcodeError';
  }
}

export interface BarcodeEngine { detect(uri: string): Promise<unknown> }

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new LocalBarcodeError('detection');
  return value as Record<string, unknown>;
}

function overlaps(a: NormalizedRect, b: NormalizedRect): boolean {
  const width = Math.max(0, Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x));
  const height = Math.max(0, Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y));
  const intersection = width * height;
  const areaA = a.width * a.height;
  const areaB = b.width * b.height;
  return intersection / (areaA + areaB - intersection) >= 0.5 || intersection / Math.min(areaA, areaB) >= 0.85;
}

function mergeDetections(masks: NormalizedRect[]): NormalizedRect[] {
  const merged: NormalizedRect[] = [];
  for (const mask of masks.sort((a, b) => a.y - b.y || a.x - b.x || b.width - a.width || b.height - a.height)) {
    let current = mask;
    for (let i = 0; i < merged.length;) {
      const other = merged[i];
      if (!overlaps(current, other)) { i++; continue; }
      const x = Math.min(current.x, other.x);
      const y = Math.min(current.y, other.y);
      const right = Math.max(current.x + current.width, other.x + other.width);
      const bottom = Math.max(current.y + current.height, other.y + other.height);
      current = { ...current, x, y, width: right - x, height: bottom - y,
        reason: current.reason === 'QR코드' || other.reason === 'QR코드' ? 'QR코드' : '바코드' };
      merged.splice(i, 1);
      i = 0;
    }
    merged.push(current);
  }
  return merged.sort((a, b) => a.y - b.y || a.x - b.x).map(mask => ({ ...mask,
    id: `barcode-${[mask.x, mask.y, mask.x + mask.width, mask.y + mask.height].map(n => Math.round(n * 1_000_000)).join('-')}`,
  }));
}

export function createBarcodeReader(loadEngine: () => BarcodeEngine) {
  return async (image: LocalImage): Promise<NormalizedRect[]> => {
    if (!image.uri.startsWith('file://') || ![image.width, image.height].every(n => Number.isFinite(n) && n > 0)) {
      throw new LocalBarcodeError('image');
    }
    try {
      const result = object(await loadEngine().detect(image.uri));
      if (result.width !== image.width || result.height !== image.height || !Array.isArray(result.boxes)) {
        throw new LocalBarcodeError('detection');
      }
      const masks: NormalizedRect[] = [];
      for (const value of result.boxes) {
        const box = object(value);
        const coordinates = [box.x, box.y, box.width, box.height];
        if (!coordinates.every(n => typeof n === 'number' && Number.isFinite(n)) || !['qr', 'barcode'].includes(String(box.format))) {
          throw new LocalBarcodeError('detection');
        }
        const [left, top, width, height] = coordinates as number[];
        if (width <= 0 || height <= 0 || left + width <= 0 || top + height <= 0 || left >= 1 || top >= 1) {
          throw new LocalBarcodeError('detection');
        }
        const horizontal = width * image.width >= height * image.height;
        const linear = box.format === 'barcode';
        const padX = Math.max(2 / image.width, width * (linear && !horizontal ? 0.15 : 0.02));
        const padY = Math.max(2 / image.height, height * (linear && horizontal ? 0.15 : 0.02));
        const x = Math.max(0, left - padX);
        const y = Math.max(0, top - padY);
        const right = Math.min(1, left + width + padX);
        const bottom = Math.min(1, top + height + padY);
        masks.push({ id: '', x, y, width: right - x, height: bottom - y, source: 'automatic',
          reason: box.format === 'qr' ? 'QR코드' : '바코드' });
      }
      return mergeDetections(masks);
    } catch (error) {
      if (error instanceof LocalBarcodeError) throw error;
      const code = typeof error === 'object' && error && 'code' in error ? String(error.code) : '';
      const message = error instanceof Error ? error.message : '';
      throw new LocalBarcodeError(`${code} ${message}`.includes('ERR_BARCODE_IMAGE') ? 'image' : 'detection');
    }
  };
}
