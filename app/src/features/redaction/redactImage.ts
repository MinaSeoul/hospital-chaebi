import type { LocalImage } from './types';
export const MAX_OUTPUT_SIDE = 2400;
export function outputSize(image: LocalImage) {
    const scale = Math.min(1, MAX_OUTPUT_SIDE / Math.max(image.width, image.height));
    return { width: Math.round(image.width * scale), height: Math.round(image.height * scale) };
}
