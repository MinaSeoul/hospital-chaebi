import type { LocalImage } from '../redaction/types';
import { canAutomaticallyCrop, fullImageQuad, validDocumentQuad, type DocumentQuad } from './documentGeometry';

export type AlbumPreview = {
  image: LocalImage;
  corners: DocumentQuad | null;
  status: 'corrected' | 'no_boundary' | 'uncertain_boundary' | 'failed';
};

export interface AlbumImageEngine {
  detectDocument(uri: string): Promise<number[][] | null>;
  rectifyDocument(uri: string, corners: number[][]): Promise<LocalImage>;
  rotateDocument?(uri: string): Promise<LocalImage>;
}

export function createAlbumProcessor(deps: {
  engine(): AlbumImageEngine;
  remove(uri: string): Promise<void>;
}) {
  async function validateOutput(input: LocalImage, output: LocalImage, isCurrent: () => boolean): Promise<LocalImage | null> {
    const owned = output?.uri?.startsWith('file://') && output.uri !== input.uri;
    if (!owned) throw new Error('보정한 사진을 확인하지 못했어요.');
    if (!isCurrent()) { await deps.remove(output.uri); return null; }
    if (![output.width, output.height].every(n => Number.isInteger(n) && n > 0 && n <= 3200)) {
      await deps.remove(output.uri);
      throw new Error('보정한 사진 크기를 확인하지 못했어요.');
    }
    return output;
  }
  const processor = {
    async detect(image: LocalImage): Promise<DocumentQuad | null> {
      const result = await deps.engine().detectDocument(image.uri);
      if (result === null) return null;
      if (!Array.isArray(result) || result.some(p => !Array.isArray(p) || p.length !== 2)) {
        throw new Error('문서 영역을 확인하지 못했어요.');
      }
      const quad = result.map(([x, y]) => ({ x, y }));
      if (!validDocumentQuad(quad)) throw new Error('문서 영역을 확인하지 못했어요.');
      return quad;
    },
    async correct(image: LocalImage, quad: DocumentQuad, isCurrent: () => boolean): Promise<LocalImage | null> {
      if (!validDocumentQuad(quad)) throw new Error('문서 모서리를 다시 맞춰 주세요.');
      if (!isCurrent()) return null;
      const corrected = await deps.engine().rectifyDocument(image.uri, quad.map(p => [p.x, p.y]));
      return validateOutput(image, corrected, isCurrent);
    },
    async rotate(image: LocalImage, isCurrent: () => boolean): Promise<LocalImage | null> {
      if (!isCurrent()) return null;
      const engine = deps.engine();
      if (!engine.rotateDocument) throw new Error('사진 회전 기능을 포함한 개발 앱이 필요해요.');
      return validateOutput(image, await engine.rotateDocument(image.uri), isCurrent);
    },
    async autoPreview(image: LocalImage, isCurrent: () => boolean): Promise<AlbumPreview | null> {
      if (!isCurrent()) return null;
      let corners: DocumentQuad | null = null;
      try {
        corners = await processor.detect(image);
        if (!isCurrent()) return null;
        const crop = corners && canAutomaticallyCrop(corners) ? corners : null;
        const corrected = await processor.correct(image, crop ?? fullImageQuad(), isCurrent);
        return corrected ? { image: corrected, corners,
          status: crop ? 'corrected' : corners ? 'uncertain_boundary' : 'no_boundary' } : null;
      } catch {
        return isCurrent() ? { image, corners, status: 'failed' } : null;
      }
    },
  };
  return processor;
}
