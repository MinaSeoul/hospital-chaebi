export type NormalizedRect = {
    kind?: 'rect';
    id: string;
    x: number;
    y: number;
    width: number;
    height: number;
    source: 'automatic' | 'manual';
    reason?: string;
};
export type BrushPoint = { x: number; y: number };
export type BrushStroke = {
    kind: 'stroke';
    id: string;
    x1: number;
    y1: number;
    x2: number;
    y2: number;
    via?: BrushPoint[];
    thickness: number;
    source: 'manual';
};
export type RedactionMask = NormalizedRect | BrushStroke;
export type OcrFrame = {
    x: number;
    y: number;
    w: number;
    h: number;
};
export type OCRElement = {
    text: string;
    frame: OcrFrame;
};
export type OCRLine = {
    text: string;
    frame: OcrFrame;
    elements: OCRElement[];
};
export type LocalImage = {
    uri: string;
    width: number;
    height: number;
    orientation?: {
        degrees: 0 | 90 | 180 | 270;
        status: 'upright' | 'rotated' | 'uncertain' | 'manual';
    };
};
