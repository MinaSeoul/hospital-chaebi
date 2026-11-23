import type { LocalImage } from '../redaction/types';

export interface CaptureAvailability {
  available: boolean;
  message: string;
}

export interface CaptureResult {
  status: 'completed' | 'partial' | 'failed' | 'cancelled';
  pages: LocalImage[];
  failedPages: number[];
  cleanupFailures: number;
}

export interface CaptureDependencies {
  checkAvailability(): Promise<CaptureAvailability>;
  scan(maxPages: number): Promise<{ status: 'success' | 'cancel'; images: string[] }>;
  prepareImage(uri: string): Promise<LocalImage>;
  removeScanFile(uri: string): Promise<void>;
}
