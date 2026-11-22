import { Platform, TurboModuleRegistry } from 'react-native';
import { getDocumentScannerModule } from '../../../modules/document-scanner';
import { createScannedWorkingCopy } from '../redaction/fileCleanup';
import { createCaptureService } from './captureWorkflow';
import { assessAvailability } from './captureAvailability';
import type { CaptureAvailability } from './types';

function requireScanner() {
  const module = getDocumentScannerModule();
  if (!module) throw new Error('스캔 기능을 포함한 개발 빌드를 설치해 주세요.');
  return module;
}

async function checkAvailability(): Promise<CaptureAvailability> {
  if (Platform.OS !== 'ios' && Platform.OS !== 'android') return assessAvailability(Platform.OS, false, null);
  const module = getDocumentScannerModule();
  const hasScanner = Platform.OS === 'android'
    ? !!module?.scanDocument : !!TurboModuleRegistry.get('DocumentScanner');
  if (!module || !hasScanner) return assessAvailability(Platform.OS, false, null);
  await module.clearExpiredFiles();
  return assessAvailability(Platform.OS, hasScanner, await module.getCapabilities());
}

export const documentCapture = createCaptureService({
  checkAvailability,
  async scan(maxPages) {
    if (Platform.OS === 'android') {
      const module = requireScanner();
      if (!module.scanDocument) throw new Error('안드로이드 스캔 기능을 포함한 개발 빌드를 설치해 주세요.');
      return module.scanDocument(maxPages);
    }
    // Expo Go의 getEnforcing 오류를 피하기 위한 지연 로딩.
    const scanner = await import('react-native-document-scanner-plugin');
    const result = await scanner.default.scanDocument({
      responseType: scanner.ResponseType.ImageFilePath, croppedImageQuality: 100,
    });
    if (result.status !== 'success' && result.status !== 'cancel') throw new Error('스캔 결과를 확인하지 못했습니다.');
    return { status: result.status, images: result.scannedImages ?? [] };
  },
  prepareImage: createScannedWorkingCopy,
  removeScanFile: uri => requireScanner().removeScanFile(uri),
});
