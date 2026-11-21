import { Platform, TurboModuleRegistry } from 'react-native';
import { getDocumentOcrModule } from '../../../modules/document-ocr';
import { createCaptureService, MAX_SCAN_PAGES } from './captureWorkflow';
import { assessAvailability } from './captureAvailability';
import type { CaptureAvailability } from './types';

function requireOcr() {
  const module = getDocumentOcrModule();
  if (!module) throw new Error('스캔 기능을 포함한 개발 빌드를 설치해 주세요.');
  return module;
}

async function checkAvailability(): Promise<CaptureAvailability> {
  if (Platform.OS !== 'ios' && Platform.OS !== 'android') {
    return assessAvailability(Platform.OS, false, null);
  }
  const ocr = getDocumentOcrModule();
  const hasScanner = Platform.OS === 'android'
    ? !!ocr?.scanDocument
    : !!TurboModuleRegistry.get('DocumentScanner');
  if (!ocr || !hasScanner) {
    return assessAvailability(Platform.OS, hasScanner, null);
  }
  await ocr.clearExpiredFiles();
  return assessAvailability(Platform.OS, hasScanner, await ocr.getCapabilities());
}

export const documentCapture = createCaptureService({
  checkAvailability,
  async scan() {
    if (Platform.OS === 'android') {
      const ocr = requireOcr();
      if (!ocr.scanDocument) throw new Error('안드로이드 스캔 기능을 포함한 개발 빌드를 설치해 주세요.');
      return ocr.scanDocument(MAX_SCAN_PAGES);
    }
    // Expo Go의 getEnforcing 오류를 피하기 위해 스캐너를 지연 로드한다.
    const scanner = await import('react-native-document-scanner-plugin');
    const result = await scanner.default.scanDocument({
      responseType: scanner.ResponseType.ImageFilePath,
      croppedImageQuality: 100,
    });
    if (result.status !== 'success' && result.status !== 'cancel') {
      throw new Error('스캔 결과를 확인할 수 없습니다. 다시 시도해 주세요.');
    }
    return { status: result.status, images: result.scannedImages ?? [] };
  },
  recognize: uri => requireOcr().recognize(uri),
  removeScanFile: uri => requireOcr().removeScanFile(uri),
  releasePage: pageId => requireOcr().releasePage(pageId),
});
