import type { Evidence, VisitPlan } from '../../types/visitPlan';

const DOCUMENT_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const IMAGE_ID = /^([0-9a-f-]{36})_p(\d{2})$/;

export interface EvidenceImageRef {
  sourceDocumentId: string;
  sourcePage: number;
  planPage: number;
  maskedImageId: string;
  bbox: Evidence['bbox'];
}

export function documentImagePath(documentId: string, page: number): string | null {
  if (!DOCUMENT_ID.test(documentId) || !Number.isInteger(page) || page < 1 || page > 10) return null;
  return `/api/documents/${documentId}/pages/${page}/image`;
}

function validBox(value: unknown): value is NonNullable<Evidence['bbox']> {
  return Array.isArray(value) && value.length === 4 &&
    value.every(n => typeof n === 'number' && Number.isFinite(n) && n >= 0 && n <= 1) &&
    value[0] < value[2] && value[1] < value[3];
}

export function resolveEvidenceImage(plan: VisitPlan, evidenceId: string): EvidenceImageRef | null {
  const evidence = plan.evidence.filter(item => item.id === evidenceId);
  if (evidence.length !== 1 || !Number.isInteger(evidence[0].page) || evidence[0].page < 1) return null;
  const pages = plan.document.pages.filter(page => page.number === evidence[0].page);
  if (pages.length !== 1) return null;
  const match = IMAGE_ID.exec(pages[0].masked_image_id);
  if (!match) return null;
  const sourcePage = Number(match[2]);
  if (!documentImagePath(match[1], sourcePage)) return null;
  return {
    sourceDocumentId: match[1], sourcePage, planPage: pages[0].number,
    maskedImageId: pages[0].masked_image_id,
    bbox: validBox(evidence[0].bbox) ? [...evidence[0].bbox] : null,
  };
}

/** resizeMode="contain"으로 표시한 이미지의 실제 영역에 좌표를 맞춘다. */
export function evidenceHighlightRect(
  bbox: Evidence['bbox'], imageWidth: number, imageHeight: number, viewWidth: number, viewHeight: number,
): { left: number; top: number; width: number; height: number } | null {
  if (!validBox(bbox) || ![imageWidth, imageHeight, viewWidth, viewHeight].every(n => Number.isFinite(n) && n > 0)) {
    return null;
  }
  const scale = Math.min(viewWidth / imageWidth, viewHeight / imageHeight);
  const width = imageWidth * scale;
  const height = imageHeight * scale;
  return {
    left: (viewWidth - width) / 2 + bbox[0] * width,
    top: (viewHeight - height) / 2 + bbox[1] * height,
    width: (bbox[2] - bbox[0]) * width,
    height: (bbox[3] - bbox[1]) * height,
  };
}

export function evidenceFocus(
  boxes: readonly Evidence['bbox'][], imageWidth: number, imageHeight: number, width: number, height: number,
): { scale: number; x: number; y: number } {
  const rects = boxes.flatMap(box => {
    const rect = evidenceHighlightRect(box, imageWidth, imageHeight, width, height);
    return rect ? [rect] : [];
  });
  if (!rects.length) return { scale: 1, x: 0, y: 0 };
  const left = Math.min(...rects.map(r => r.left)), top = Math.min(...rects.map(r => r.top));
  const right = Math.max(...rects.map(r => r.left + r.width)), bottom = Math.max(...rects.map(r => r.top + r.height));
  const scale = Math.max(1, Math.min(4, width / (right - left + 32), height / (bottom - top + 48)));
  const clamp = (value: number, limit: number) => Math.max(-limit, Math.min(limit, value));
  return { scale, x: clamp((width / 2 - (left + right) / 2) * scale, width * (scale - 1) / 2),
    y: clamp((height / 2 - (top + bottom) / 2) * scale, height * (scale - 1) / 2) };
}
