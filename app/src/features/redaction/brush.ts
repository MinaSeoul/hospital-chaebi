import type { BrushPoint, BrushStroke, RedactionMask } from './types';

export function brushPoints(stroke: BrushStroke): BrushPoint[] {
    return [{ x: stroke.x1, y: stroke.y1 }, ...(stroke.via ?? []), { x: stroke.x2, y: stroke.y2 }];
}

export function brushStroke(points: BrushPoint[], thickness: number, id: string): BrushStroke {
    const first = points[0];
    const last = points[points.length - 1];
    return { kind: 'stroke', source: 'manual', id, thickness,
        x1: first.x, y1: first.y, x2: last.x, y2: last.y, via: points.slice(1, -1) };
}

export function hitsMask(mask: RedactionMask, point: BrushPoint, width: number, height: number) {
    if (mask.kind !== 'stroke') return point.x >= mask.x && point.x <= mask.x + mask.width
        && point.y >= mask.y && point.y <= mask.y + mask.height;

    const points = brushPoints(mask);
    return points.slice(1).some((end, i) => {
        const start = points[i];
        const dx = (end.x - start.x) * width;
        const dy = (end.y - start.y) * height;
        const px = (point.x - start.x) * width;
        const py = (point.y - start.y) * height;
        const lengthSquared = dx * dx + dy * dy;
        const fraction = lengthSquared ? Math.max(0, Math.min(1, (px * dx + py * dy) / lengthSquared)) : 0;
        return Math.hypot(px - fraction * dx, py - fraction * dy) <= mask.thickness * width / 2 + 4;
    });
}
