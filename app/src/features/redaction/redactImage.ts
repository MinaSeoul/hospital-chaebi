import type { LocalImage } from './types';
// Match the album correction limit so masking does not discard another 25% of each dimension.
export const MAX_OUTPUT_SIDE = 3200;
export const REDACTED_JPEG_QUALITY = 0.96;
export function outputSize(image: LocalImage) {
    const scale = Math.min(1, MAX_OUTPUT_SIDE / Math.max(image.width, image.height));
    return { width: Math.round(image.width * scale), height: Math.round(image.height * scale) };
}
