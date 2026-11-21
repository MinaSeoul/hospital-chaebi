import { requireOptionalNativeModule } from 'expo-modules-core';
import type { LocalOcrPage } from '../../src/features/documentCapture/types';

interface DocumentOcrModule {
  getCapabilities(): Promise<{
    canScan: boolean;
    languages: string[];
    cameraPermission: 'authorized' | 'denied' | 'restricted' | 'notDetermined' | 'notRequired';
    unavailableReason?: string;
  }>;
  scanDocument?(maxPages: number): Promise<{ status: 'success' | 'cancel'; images: string[] }>;
  recognize(uri: string): Promise<LocalOcrPage>;
  releasePage(pageId: string): Promise<void>;
  removeScanFile(uri: string): Promise<void>;
  clearExpiredFiles(): Promise<void>;
}

export function getDocumentOcrModule(): DocumentOcrModule | null {
  return requireOptionalNativeModule<DocumentOcrModule>('DocumentOcr');
}
