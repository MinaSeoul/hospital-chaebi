import { recognizeKoreanText } from './localOcr';
import { detectPrivacyMasksBatch } from './piiDetector';
import { createOcrProcessor } from './ocrWorkflow';
import { detectBarcodeMasks } from './localBarcodes';

export const processPendingPages = createOcrProcessor(
  image => recognizeKoreanText(image.uri, image.width, image.height),
  detectPrivacyMasksBatch,
  detectBarcodeMasks,
);
