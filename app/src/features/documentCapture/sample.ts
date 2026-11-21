import { Image } from 'react-native';
import type { LocalOcrPage } from './types';

export function createSamplePage(): LocalOcrPage {
  const image = Image.resolveAssetSource(require('../../../assets/sample-scan.png'));
  if (!image) throw new Error('샘플 이미지를 불러오지 못했습니다.');
  return {
    schemaVersion: '1.0',
    pageId: 'sample-page',
    sourcePageNumber: 1,
    origin: 'synthetic',
    privacyStatus: 'unredacted',
    coordinateSpace: 'normalized-top-left',
    image: { uri: image.uri, width: 900, height: 1200, mimeType: 'image/png' },
    languages: ['ko-KR', 'en-US'],
    lines: [
      { id: 'line-1', text: '연결 확인용 가상 안내문', confidence: 1,
        box: { x: 0.08, y: 0.08, width: 0.84, height: 0.05 } },
      { id: 'line-2', text: '이름: 테스트환자', confidence: 0.99,
        box: { x: 0.08, y: 0.22, width: 0.7, height: 0.05 } },
      { id: 'line-3', text: '환자번호: TEST-000001', confidence: 0.88,
        box: { x: 0.08, y: 0.31, width: 0.84, height: 0.05 } },
      { id: 'line-4', text: '예약일: 2026년 11월 30일 09:30', confidence: 0.96,
        box: { x: 0.08, y: 0.45, width: 0.84, height: 0.05 } },
      { id: 'line-5', text: '장소: 본관 2층 검사실', confidence: 0.97,
        box: { x: 0.08, y: 0.54, width: 0.84, height: 0.05 } },
    ],
  };
}
