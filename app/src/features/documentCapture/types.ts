export interface NormalizedRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface LocalOcrLine {
  id: string;
  text: string;
  confidence: number;
  box: NormalizedRect;
}

export interface LocalOcrPage {
  schemaVersion: '1.0';
  pageId: string;
  sourcePageNumber?: number;
  origin: 'device' | 'synthetic';
  privacyStatus: 'unredacted';
  coordinateSpace: 'normalized-top-left';
  image: { uri: string; width: number; height: number; mimeType: 'image/png' };
  languages: string[];
  lines: LocalOcrLine[];
}

export interface CaptureAvailability {
  available: boolean;
  message: string;
}

export interface CaptureResult {
  status: 'completed' | 'partial' | 'failed' | 'cancelled';
  pages: LocalOcrPage[];
  failedPages: number[];
  cleanupFailures: number;
}

export interface CaptureDependencies {
  checkAvailability(): Promise<CaptureAvailability>;
  scan(): Promise<{ status: 'success' | 'cancel'; images: string[] }>;
  recognize(uri: string): Promise<LocalOcrPage>;
  removeScanFile(uri: string): Promise<void>;
  releasePage(pageId: string): Promise<void>;
}
