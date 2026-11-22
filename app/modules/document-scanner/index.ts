import { requireOptionalNativeModule } from 'expo-modules-core';

interface DocumentScannerModule {
  getCapabilities(): Promise<{
    canScan: boolean;
    cameraPermission: 'authorized' | 'denied' | 'restricted' | 'notDetermined' | 'notRequired';
    unavailableReason?: string;
  }>;
  scanDocument?(maxPages: number): Promise<{ status: 'success' | 'cancel'; images: string[] }>;
  removeScanFile(uri: string): Promise<void>;
  clearExpiredFiles(): Promise<void>;
}

export function getDocumentScannerModule(): DocumentScannerModule | null {
  return requireOptionalNativeModule<DocumentScannerModule>('LocalDocumentScanner');
}
