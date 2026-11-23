import type { OCRLine, OcrFrame } from './types';

export class LocalOcrError extends Error {
  constructor(public readonly code: 'module' | 'image' | 'language' | 'recognition') {
    super(code);
    this.name = 'LocalOcrError';
  }
}

type Box = { x: number; y: number; width: number; height: number };
type TextRegion = { text: string; boundingBox: Box; confidence?: number };
export interface OcrEngine {
  getSupportedLanguages(): Promise<string[]>;
  recognize(uri: string, options: {
    languages: string[]; scriptHints: ('korean' | 'latin')[];
    recognitionLevel: 'accurate'; languageCorrection: boolean;
  }): Promise<{ blocks: { lines: (TextRegion & { elements: TextRegion[] })[] }[] }>;
}

export function createOcrReader(loadEngine: () => OcrEngine) {
  return async (uri: string, width: number, height: number): Promise<OCRLine[]> => {
    if (![width, height].every(n => Number.isFinite(n) && n > 0)) throw new LocalOcrError('image');
    try {
      const engine = loadEngine();
      const supported = await engine.getSupportedLanguages();
      const korean = ['ko-KR', 'ko'].find(language => supported.includes(language));
      if (!korean) throw new LocalOcrError('language');
      const english = ['en-US', 'en-GB', 'en'].find(language => supported.includes(language));
      const result = await engine.recognize(uri, {
        languages: english ? [korean, english] : [korean],
        scriptHints: ['korean'], recognitionLevel: 'accurate', languageCorrection: false,
      });
      const toFrame = (box: Box): OcrFrame => {
        if (![box.x, box.y, box.width, box.height].every(Number.isFinite) || box.width <= 0 || box.height <= 0) {
          throw new LocalOcrError('recognition');
        }
        const x = Math.max(0, Math.min(1, box.x));
        const y = Math.max(0, Math.min(1, box.y));
        const right = Math.max(0, Math.min(1, box.x + box.width));
        const bottom = Math.max(0, Math.min(1, box.y + box.height));
        if (right <= x || bottom <= y) throw new LocalOcrError('recognition');
        return { x: x * width, y: y * height, w: (right - x) * width, h: (bottom - y) * height };
      };
      return result.blocks.flatMap(block => block.lines.filter(line => line.text.trim()).map(line => {
        const frame = toFrame(line.boundingBox);
        return {
          text: line.text, frame,
          elements: line.elements.filter(element => element.text.trim()).map(element => {
            const b = element.boundingBox;
            const degenerate = [b.x, b.y, b.width, b.height].every(Number.isFinite)
              && b.width >= 0 && b.height >= 0 && (b.width === 0 || b.height === 0);
            const insideLine = b.x * width >= frame.x - 1 && b.x * width <= frame.x + frame.w + 1
              && b.y * height >= frame.y - 1 && b.y * height <= frame.y + frame.h + 1;
            // ML Kit can return zero-width elements; retain their text and use the enclosing line.
            return { text: element.text, frame: degenerate && insideLine ? { ...frame } : toFrame(b) };
          }),
        };
      }));
    } catch (error) {
      if (error instanceof LocalOcrError) throw error;
      const code = typeof error === 'object' && error !== null && 'code' in error ? String(error.code) : '';
      const message = `${code}: ${error instanceof Error ? error.message : String(error)}`;
      if (/UNSUPPORTED_LANGUAGE|MODEL_NOT_AVAILABLE/.test(message)) throw new LocalOcrError('language');
      if (/IMAGE_LOAD_FAILED|INVALID_SOURCE/.test(message)) throw new LocalOcrError('image');
      if (/NitroOcr|HybridObject|native module/i.test(message)) throw new LocalOcrError('module');
      throw new LocalOcrError('recognition');
    }
  };
}
