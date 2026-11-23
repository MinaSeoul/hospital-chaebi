import { recognizeKoreanText } from './localOcr';
import { detectPrivacyMasksBatch } from './piiDetector';
import { createOcrProcessor } from './ocrWorkflow';

export const processPendingPages = createOcrProcessor(
  image => recognizeKoreanText(image.uri, image.width, image.height),
  detectPrivacyMasksBatch,
);
