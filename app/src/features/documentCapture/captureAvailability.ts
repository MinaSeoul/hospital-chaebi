import type { CaptureAvailability } from './types';

interface Capabilities {
  canScan: boolean;
  cameraPermission: string;
  languages: string[];
  unavailableReason?: string;
}

export function assessAvailability(
  platform: string,
  hasScanner: boolean,
  capabilities: Capabilities | null,
): CaptureAvailability {
  if (platform !== 'ios' && platform !== 'android') {
    return { available: false, message: '실제 스캔은 아이폰과 안드로이드에서 지원합니다.' };
  }
  if (!hasScanner || !capabilities) {
    return { available: false, message: '실제 스캔에는 개발 빌드가 필요합니다. Expo Go에서는 샘플을 이용해 주세요.' };
  }
  if (capabilities.cameraPermission === 'denied' || capabilities.cameraPermission === 'restricted') {
    return { available: false, message: '카메라 접근이 제한되어 있습니다. 휴대폰 설정에서 병원채비의 카메라 권한을 확인해 주세요.' };
  }
  if (!capabilities.canScan) {
    return { available: false, message: capabilities.unavailableReason || '이 기기는 문서 스캔을 지원하지 않습니다.' };
  }
  if (!capabilities.languages.some(language => language.startsWith('ko'))) {
    return { available: false, message: '이 기기의 OCR에서 한국어를 지원하지 않습니다. 운영체제와 앱을 업데이트해 주세요.' };
  }
  return { available: true, message: platform === 'android'
    ? '사진은 휴대폰 안에서 처리합니다. 첫 스캔에는 구성요소 다운로드가 필요할 수 있습니다.'
    : '사진과 인식 결과는 휴대폰 안에서 처리합니다.' };
}
