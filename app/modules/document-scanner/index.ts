import { requireOptionalNativeModule } from 'expo-modules-core';
import type { LocalImage } from '../../src/features/redaction/types';

interface DocumentScannerModule {
  getCapabilities(): Promise<{
    canScan: boolean;
    cameraPermission: 'authorized' | 'denied' | 'restricted' | 'notDetermined' | 'notRequired';
    unavailableReason?: string;
  }>;
  scanDocument?(maxPages: number): Promise<{ status: 'success' | 'cancel'; images: string[] }>;
  detectDocument?(uri: string): Promise<number[][] | null>;
  rectifyDocument?(uri: string, corners: number[][]): Promise<LocalImage>;
  rotateDocument?(uri: string): Promise<LocalImage>;
  removeScanFile(uri: string): Promise<void>;
  clearExpiredFiles(): Promise<void>;
}

export function getDocumentScannerModule(): DocumentScannerModule | null {
  return requireOptionalNativeModule<DocumentScannerModule>('LocalDocumentScanner');
}
