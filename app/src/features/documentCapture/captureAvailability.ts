import type { CaptureAvailability } from './types';

interface Capabilities {
  canScan: boolean;
  cameraPermission: string;
  unavailableReason?: string;
}

export function assessAvailability(
  platform: string, hasScanner: boolean, capabilities: Capabilities | null,
): CaptureAvailability {
  if (platform !== 'ios' && platform !== 'android') {
    return { available: false, message: '문서 스캔은 아이폰과 안드로이드에서 사용할 수 있습니다.' };
  }
  if (!hasScanner || !capabilities) {
    return { available: false, message: '스캔 기능을 포함한 개발 빌드를 설치해 주세요. 앨범 사진은 직접 선택할 수 있습니다.' };
  }
  if (capabilities.cameraPermission === 'denied' || capabilities.cameraPermission === 'restricted') {
    return { available: false, message: '휴대폰 설정에서 병원채비의 카메라 권한을 확인해 주세요.' };
  }
  if (!capabilities.canScan) {
    return { available: false, message: capabilities.unavailableReason || '이 기기는 문서 스캔을 지원하지 않습니다.' };
  }
  return { available: true, message: '' };
}
