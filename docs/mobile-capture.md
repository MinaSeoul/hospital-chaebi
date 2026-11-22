# 문서 스캔·개인정보 가림

촬영 → 보정본 저장 → 기기 내 OCR → 개인정보 탐지·수정 → 가림 이미지 생성 → 전송.

## 실행

실행 위치: `app/`. Node.js 24, 개발 빌드 사용. Expo Go는 네이티브 스캐너·OCR을 실행하지 못한다.

```sh
npm ci
npm run android:device
# 또는 Mac에서
npm run ios:device
```

- iOS: Xcode, Apple 계정, USB 연결·개발자 모드. `ios/*.xcworkspace`의 Signing & Capabilities에서 Personal Team 지정. 무료 계정은 7일 후 재설치.
- Android: JDK 21, Android SDK·`ANDROID_HOME`, USB 디버깅. API 24 이상, Google Play 서비스, 카메라, RAM 1.7GB 이상. 첫 스캔 시 구성요소 다운로드. 한국어 OCR 모델은 앱에 포함.
- Windows CMake 중간 파일은 `~/.cache/hospital-chaebi/`에 저장한다. 긴 경로로 인한 Ninja 오류를 줄이기 위한 설정이다.
- 앱 설치 후 같은 네트워크에서 `npm run start:dev` 실행.
- 네이티브 의존성·설정 변경 시 `npx expo prebuild --platform android` 또는 `--platform ios` 후 재빌드.
- `app/.env.local`의 `EXPO_PUBLIC_API_BASE_URL`이 비어 있으면 예시 결과 사용. `EXPO_PUBLIC_*`는 앱에 공개되므로 Azure 키를 넣지 않는다.
- 실제 API 연결은 [서버 설정](../server/README.md#앱-연결) 참조. `EXPO_PUBLIC_USE_MOCK=false`로 설정한다. iPhone에서는 같은 네트워크의 서버 주소(`http://<서버 IP>:8000`)를 사용하고 API 서버를 `--host 0.0.0.0`으로 실행한다.
- 개발 빌드의 `보내기 전에` → `Azure OCR 확인`에서 가린 사진을 업로드하고 저장된 OCR 결과를 조회한다. 일정 생성은 호출하지 않는다.

## 구성

| 영역 | 구현 |
| --- | --- |
| 스캔 | iOS VisionKit, Android ML Kit Document Scanner (`BASE` 모드) |
| 기기 내 OCR | `react-native-nitro-ocr`: iOS Apple Vision, Android ML Kit Korean |
| 개인정보 탐지 | `redaction/piiDetector.ts`, 여러 페이지의 인식 결과를 함께 검사 |
| 가림·전송 | `redact` → `redact-edit` → `redact-complete`. 가림을 합친 JPEG만 전송 |

iOS 호환 수정은 `app/patches/`에 있으며 `npm ci`의 `postinstall`에서 함께 적용된다.

- `react-native-nitro-ocr+0.1.0-beta.0.patch`: Apple Vision API와 한국어 단어 좌표 처리 호환 수정.
- `react-native-nitro-modules+0.35.10.patch`: React Native 0.88의 `installJSIBindingsWithRuntime:callInvoker:` 초기화 콜백을 기존 Nitro 설치 코드로 연결한다. 이 패치가 없으면 iOS 빌드는 성공해도 첫 OCR 실행에서 `installJSIBindingsWithRuntime: was not called` 오류가 발생한다.

Nitro 패치 적용 후 iOS 개발 앱을 다시 빌드·설치해야 한다.

`documentCapture.capture(maxPages)`는 보정본 `{ uri, width, height }[]`를 반환한다. OCR은 호출하지 않는다. 한 번에 최대 5장. 일부 파일 준비 실패 시 `failedPages`에 촬영 순서를 반환한다.

`redaction/processOcr.ts`가 대기 중인 페이지만 인식한다. 재진입·중복 호출은 같은 작업을 공유하며, 명시적인 재시도만 해당 페이지를 다시 읽는다. 언어 교정은 끄고 한국어 지원 여부를 확인한다.

## 가림 연결 규격

- 기준 이미지: `CapturedPage.source`. 기기 내 OCR과 화면 가림에 같은 파일 사용.
- OCR: `OCRLine { text, frame, elements }`. `frame`은 좌상단 기준 픽셀 `{ x, y, w, h }`.
- 가림: `RedactionMask[]`. 좌상단 기준 0~1 좌표. 화면·출력 크기에 맞춰 변환.
- 상태: `pending`, `processing`, `succeeded`, `empty`, `failed`. 빈 결과·실패는 직접 확인하기 전까지 다음 단계 차단.
- 수동 수정은 자동 탐지를 다시 실행해도 유지. 가림 변경 시 이전 출력은 전송 불가.
- `getRedactedFiles()`로 모든 페이지의 최신 가림 출력 확인 후 전송. 가림 전 이미지·OCR 텍스트는 전송하지 않는다.
- 모든 원본 이미지가 표시된 뒤에만 가림 이미지를 생성한다. 사진 교체·로딩 실패·화면 해제 시 해당 이미지의 준비 상태를 지운다.

서버 Azure OCR은 가린 문서의 정보 추출용이며 기기 내 개인정보 탐지와 별개다.

## 파일 수명

앱이 소유한 스캐너 파일은 작업본 복사 직후 삭제한다. Android 스캐너 SDK의 원본은 Google Play 서비스에서 관리한다. 앨범 선택·이미지 변환·가림 캡처 중간 파일도 사용 후 해제한다. 작업본과 가림 출력은 페이지 삭제, 재편집, 촬영 흐름 종료 시 정리한다. 앱 종료로 남은 소유 파일은 24시간 경과 후 다음 촬영 화면 진입에서 정리한다. 현재 세션의 파일과 앨범 원본은 삭제 대상에서 제외한다.

## 검증

```sh
npm run typecheck
npm test
```

기기 확인: 1장·여러 장 촬영, 회전 후 가림 위치, 한국어 인식, 수정 후 재진입, 인식 실패·직접 확인, 촬영 취소, 전송 실패·재시도, 완료·취소 후 파일 삭제. 자동 가림 결과에서 누락된 손글씨·바코드·QR은 직접 가린다.
