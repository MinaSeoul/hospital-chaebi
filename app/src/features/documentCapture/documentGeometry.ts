export type DocumentPoint = { x: number; y: number };
export type DocumentQuad = [DocumentPoint, DocumentPoint, DocumentPoint, DocumentPoint];

export function fullImageQuad(): DocumentQuad {
  return [{ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 1, y: 1 }, { x: 0, y: 1 }];
}

export function validDocumentQuad(points: DocumentPoint[]): points is DocumentQuad {
  if (points.length !== 4 || points.some(p => !Number.isFinite(p.x) || !Number.isFinite(p.y)
    || p.x < 0 || p.x > 1 || p.y < 0 || p.y > 1)) return false;
  let area = 0;
  for (let i = 0; i < 4; i++) {
    const a = points[i], b = points[(i + 1) % 4], c = points[(i + 2) % 4];
    if ((b.x - a.x) * (c.y - b.y) - (b.y - a.y) * (c.x - b.x) <= 0.0001) return false;
    if (Math.hypot(b.x - a.x, b.y - a.y) < 0.03) return false;
    area += a.x * b.y - b.x * a.y;
  }
  return area / 2 >= 0.02;
}

export function canAutomaticallyCrop(corners: DocumentQuad): boolean {
  if (!validDocumentQuad(corners)) return false;
  const twiceArea = corners.reduce((sum, p, i) => {
    const next = corners[(i + 1) % corners.length];
    return sum + p.x * next.y - next.x * p.y;
  }, 0);
  // Small rectangles may be tables or message bubbles rather than the paper edge.
  return twiceArea / 2 >= 0.65;
}

export function moveDocumentCorner(quad: DocumentQuad, index: number, point: DocumentPoint): DocumentQuad {
  const next = quad.map((p, i) => i === index
    ? { x: Math.max(0, Math.min(1, point.x)), y: Math.max(0, Math.min(1, point.y)) } : p);
  return validDocumentQuad(next) ? next : quad;
}
