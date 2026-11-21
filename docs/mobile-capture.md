# 문서 스캔·OCR

문서 스캔 및 기기 내 한국어 OCR 모듈.

## 실행

- 실행 위치: `app/`
- 런타임: Node.js 24
- 실행 환경: 개발 빌드. Expo Go는 샘플 미리보기만 지원.

```sh
npm ci
```

| 플랫폼 | 빌드 환경 | 설치 명령 |
| --- | --- | --- |
| iOS | Mac, Xcode, Apple 계정, USB 연결·개발자 모드 | `npm run ios:device` |
| Android | Android SDK, `ANDROID_HOME`, JDK 21, USB 디버깅 | `npm run android:device` |

- iOS 서명: `ios/*.xcworkspace` → Signing & Capabilities → Personal Team. 무료 계정은 7일 후 재설치. Bundle ID 변경 시 `app.json`에도 반영.
- Android 요구사항: API 24 이상, Google Play 서비스, 카메라, RAM 1.7GB 이상. 첫 스캔 시 구성요소 다운로드. OCR 모델은 앱에 포함.

설치 후 PC와 휴대폰을 같은 네트워크에 연결한다.

```sh
npm run start:dev
```

네이티브 코드·의존성 변경 시 재빌드. 설정 변경 시 `npx expo prebuild --platform ios` 또는 `--platform android` 실행 후 빌드.

## 화면 연동

```tsx
<DocumentCaptureScreen onReviewPrivacy={openPrivacyScreen} />
```

- 진입점: [documentCapture/index.ts](../app/src/features/documentCapture/index.ts)
- 콜백: `(pages: LocalOcrPage[]) => void | Promise<void>`
- 출력: 가림 전 PNG·OCR 결과. 서버 `DocumentEvidence`와 별개.
- 연결 조건: 모든 전달 페이지가 실제 촬영 결과이고 인식된 글자가 있을 것.
- 콜백 성공 시 수신 화면에서 파일 관리. 실패 시 스캔 화면에서 유지.

| 결과 항목 | 형식·의미 |
| --- | --- |
| `image` | 방향 보정된 PNG와 픽셀 크기. OCR·가림 좌표의 기준 |
| `lines[].box` | 줄 단위 `{x, y, width, height}`, 좌상단 원점, 0~1 |
| `lines[].confidence` | 문자 인식 점수. 개인정보 포함 여부와 무관 |
| `sourcePageNumber` | 촬영 순서, 1부터 시작. 일부 실패해도 유지 |
| `status` | `capture()` 처리 상태: `completed`, `partial`, `failed`, `cancelled` |
| `pages` / `failedPages` | `capture()`의 성공한 페이지 / 실패한 촬영 순서 |
| `cleanupFailures` | 임시 파일 삭제 실패 수. `CaptureError`에도 포함 |

픽셀 좌표 변환: `toPixelRect(box, image.width, image.height)`. `contain` 표시 시 이미지 여백 반영. 문자열 일부만 가릴 경우 별도 위치 추정 필요.

가림 결과는 별도 파일로 저장한다. 완료·취소 시 `await documentCapture.releasePages(pages)`로 입력 PNG를 삭제한다. 반환값은 삭제 실패 수.

입력 이미지·OCR 텍스트는 업로드·로그 대상에서 제외한다. 앱의 촬영 JPEG는 OCR 후 삭제. Android SDK 원본은 Google Play 서비스에서 관리. 남은 앱 임시 파일은 24시간 경과 후 다음 `checkAvailability()` 호출에서 정리.

## 검증

```sh
npm run typecheck
npm test
```

기기 확인: 권한 거절·재허용, 첫 스캔 다운로드, 촬영 취소·재시도, 1장·5장·초과 촬영, 일부 실패·빈 OCR 결과, 회전 후 좌표 정렬, 필기·체크표시 인식, 화면 종료·가림 완료·취소 후 파일 삭제.

타입: [types.ts](../app/src/features/documentCapture/types.ts). 네이티브 구현: [document-ocr](../app/modules/document-ocr) — iOS VisionKit·Apple Vision, Android ML Kit Scanner·Text Recognition.
