# 문서 스캔·개인정보 가림

촬영 또는 앨범 선택 → 문서 보정·확인 → 기기 내 OCR·QR/바코드 탐지 → 가림 영역 확인·수정 → 가림 이미지 생성 → 전송.

## 실행

실행 위치: `app/`. Node.js 24, 개발 빌드 사용. Expo Go는 네이티브 스캐너·OCR·바코드 탐지를 실행하지 못한다.

```sh
npm ci
npm run android:device
# 또는 Mac에서
npm run ios:device
```

- iOS: Xcode, Apple 계정, USB 연결·개발자 모드. `ios/*.xcworkspace`의 Signing & Capabilities에서 Personal Team 지정. 무료 계정은 7일 후 재설치.
- Android: JDK 21, Android SDK·`ANDROID_HOME`, USB 디버깅. API 24 이상, Google Play 서비스, 카메라, RAM 1.7GB 이상. 첫 스캔 시 구성요소 다운로드. 한국어 OCR 모델은 앱에 포함.
- Windows CMake 중간 파일은 `~/.cache/hospital-chaebi/`에 저장한다. 긴 경로로 인한 Ninja 오류를 줄이기 위한 설정이다.
- Windows의 `GRADLE_USER_HOME`도 프로젝트 하위의 긴 경로 대신 `%USERPROFILE%\.gradle` 등 짧은 경로를 사용한다.
- 앱 설치 후 같은 네트워크에서 `npm run start:dev` 실행.
- 네이티브 의존성·설정 변경 시 `npx expo prebuild --platform android` 또는 `--platform ios` 후 재빌드.
- `app/.env.local`의 `EXPO_PUBLIC_API_BASE_URL`이 비어 있으면 예시 결과 사용. `EXPO_PUBLIC_*`는 앱에 공개되므로 Azure 키를 넣지 않는다.
- 실제 API 연결은 [서버 설정](../server/README.md#앱-연결) 참조. `EXPO_PUBLIC_USE_MOCK=false`로 설정한다. iPhone에서는 같은 네트워크의 서버 주소(`http://<서버 IP>:8000`)를 사용하고 API 서버를 `--host 0.0.0.0`으로 실행한다.
- 개발 빌드의 `보내기 전에` → `Azure OCR 확인`에서 가린 사진을 업로드하고 저장된 OCR 결과를 조회한다. 일정 생성은 호출하지 않는다.

## 구성

| 영역 | 구현 |
| --- | --- |
| 촬영 | iOS VisionKit, Android ML Kit Document Scanner (`BASE_WITH_FILTER` 모드) |
| 앨범 선택 | iOS·Android 사진 선택기 → 자동 보정 미리보기 |
| 앨범 보정 | `modules/document-scanner/AlbumDocumentImage`: iOS Apple Vision·Core Image, Android OpenCV |
| 기기 내 OCR | `react-native-nitro-ocr`: iOS Apple Vision, Android ML Kit Korean |
| QR·바코드 탐지 | `modules/document-barcodes`: iOS Vision, Android ML Kit Barcode Scanning. Android 모델은 앱에 포함 |
| 개인정보 탐지 | `redaction/piiDetector.ts`, 여러 페이지의 인식 결과를 함께 검사 |
| 가림·전송 | `redact` → `redact-edit` → `redact-complete`. 가림을 합친 JPEG만 전송 |

iOS 호환 수정은 `app/patches/`에 있으며 `npm ci`의 `postinstall`에서 함께 적용된다.

- `react-native-nitro-ocr+0.1.0-beta.0.patch`: Apple Vision API와 한국어 단어 좌표 처리 호환 수정.
- `react-native-nitro-modules+0.35.10.patch`: React Native 0.88의 `installJSIBindingsWithRuntime:callInvoker:` 초기화 콜백을 기존 Nitro 설치 코드로 연결한다. 이 패치가 없으면 iOS 빌드는 성공해도 첫 OCR 실행에서 `installJSIBindingsWithRuntime: was not called` 오류가 발생한다.

Nitro 패치 적용 후 iOS 개발 앱을 다시 빌드·설치해야 한다.

`documentCapture.capture(maxPages)`는 공식 촬영 스캐너의 보정본 `{ uri, width, height }[]`를 반환한다. OCR은 호출하지 않는다. 한 번에 최대 5장이고 기존 페이지 수를 뺀 만큼만 추가한다. 일부 파일 준비 실패 시 `failedPages`에 결과 순서를 반환한다.

Android 촬영은 `BASE_WITH_FILTER` 모드를 사용한다. 촬영 후 미리보기의 필터 메뉴에서 보정 방식을 선택한다. 이 모드는 필터 선택 기능을 제공하며, 특정 필터를 자동 적용하는 설정은 아니다. 얼룩·손가락 제거 기능은 켜지 않는다. 스캐너에서 확정한 이미지가 OCR·바코드 탐지와 가림의 기준이 된다.

앨범은 두 플랫폼 모두 사진 선택기를 바로 연다. 사진을 고르면 `review`에서 테두리 탐지·원근 보정을 실행하고 보정본을 먼저 표시한다. `이 사진 사용`으로 확정하거나, `범위 수정`으로 네 모서리를 조정한다. `원본 보기`에서 보정 전 사진을 비교하고 `원본으로 계속`을 선택할 수 있다.

테두리가 없거나 탐지 영역이 사진 면적의 65%보다 작으면 자르지 않고 밝기만 보정한다. 작은 표·메시지 영역을 문서 전체로 오인해 자르는 것을 줄이기 위한 제한이며, 수동 범위 수정에는 적용하지 않는다. 처리 실패 시 원본을 표시한다.

앨범 보정에는 컬러 화이트닝을 적용한다. 영역별 무채색 밝기 분포에서 종이 밝기를 추정하고, 영역 사이를 보간해 완만한 조명 차이를 줄인다. RGB를 같은 비율로 높이며 최대 증폭은 2.2배다. 색상별 잘림을 막아 형광펜 색을 유지한다. 이미 흰 사진이나 배경을 추정하기 어려운 사진은 밝기를 유지한다. 흑백 변환·문자 제거는 사용하지 않으며, 짙고 경계가 뚜렷한 그림자는 남을 수 있다. `원본으로 계속`은 화이트닝도 건너뛴다.

앨범·일괄 처리의 보정본은 긴 변 1,600px 이하의 기기 내 OCR로 0·90·180·270도 방향을 비교한다. 수평으로 읽힌 글자 수와 인식 점수를 사용하며 사진의 가로·세로 비율은 판단에 사용하지 않는다. 최소 3줄·30자, 1·2위 점수 차이 조건을 만족할 때만 회전한다. 글자가 적거나 방향이 섞였거나 인식에 실패하면 그대로 두고 `orientation.status=uncertain`으로 표시한다. 방향 판독 문자열은 저장·전송하지 않는다. 전체 해상도의 가림용 OCR·코드 탐지는 회전한 최종 이미지에서 실행한다.

미리보기의 `사진 돌리기`는 표시 중인 사진을 오른쪽으로 90도 회전한다. 테두리·밝기 보정이나 자동 방향 판단을 다시 실행하지 않는다. 가로 문서는 가로 형태를 유지할 수 있다. 촬영 경로의 회전은 공식 스캐너 미리보기를 사용한다.

- `detectDocument(uri)`: 좌상단부터 시계 방향으로 0~1 좌표 네 개, 미탐지 시 `null`.
- `rectifyDocument(uri, corners)`: 원근·밝기·방향을 보정한 새 JPEG `{ uri, width, height, orientation }`. 긴 변 최대 3,200px.
- `rotateDocument(uri)`: 표시 중인 작업 사본을 90도 회전한 새 JPEG. `orientation`은 `{ degrees, status }`이며 회전각은 시계 방향이다.
- 처리 위치: 앱 캐시의 작업 사본. 원본 앨범 사진은 수정하지 않는다.
- 보정 확정 후에만 새 페이지를 만들며, OCR·바코드·가림은 모두 확정한 이미지 좌표를 사용한다.
- 범위를 수정하는 동안 이전 보정본을 유지한다. 새 보정본 확정·사진 교체·화면 종료 시 미사용 보정본을 삭제한다. 화면 종료 뒤 늦게 도착한 결과도 삭제한다.

`redaction/processOcr.ts`가 대기 중인 페이지의 OCR과 QR·바코드 탐지를 실행한다. 재진입·중복 호출은 같은 작업을 공유한다. 재시도는 실패한 탐지기만 실행한다. OCR은 언어 교정을 끄고 한국어 지원 여부를 확인한다.

QR·바코드는 내용과 관계없이 가림 후보로 추가한다. 네이티브 모듈은 위치·형식만 반환하며, 해독한 문자열은 반환·저장·전송하지 않는다. 각 탐지기는 실패를 별도로 처리하므로 OCR에 실패해도 바코드 가림은 유지된다. 새 모듈 적용 시 Android·iOS 개발 앱을 각각 재빌드한다.

iOS에서는 Vision이 인식하지 못한 가로형 바코드를 위해 위치 전용 줄무늬 검사를 함께 실행한다. 축소본에서 세로 경계가 밀집한 영역을 찾고, 원본 해상도의 다섯 줄에서 명암 대비·반복 횟수·줄무늬 일치도를 확인한다. 촘촘한 막대가 축소 과정에서 사라지는 것을 피하며, 일반 글자와 표를 제외하는 조건을 적용한다. 코드 내용은 해독하지 않는다. 흐리거나 크게 기울어진 코드 등은 여전히 수동 확인이 필요하다.

전체 이미지 탐지 후 겹치는 가로 띠 영역을 추가 검사한다. 탐지용 사본만 세로로 늘려 높이가 낮은 1차원 바코드를 보완하며, 결과는 원래 이미지 좌표로 환산한다. Android의 추가 탐지에서 형식이 식별되지 않은 후보는 세로 줄무늬·명암 대비를 확인해 일반 글자 오탐을 줄인다. 겹치는 탐지 결과는 영역을 합쳐 하나의 가림으로 표시한다. 보정본과 업로드 이미지에는 탐지용 변형을 적용하지 않는다.

## 가림 연결 규격

- 기준 이미지: `CapturedPage.source`. 기기 내 OCR·바코드 탐지·화면 가림에 같은 파일 사용.
- OCR: `OCRLine { text, frame, elements }`. `frame`은 좌상단 기준 픽셀 `{ x, y, w, h }`.
- 가림: `RedactionMask[]`. 좌상단 기준 0~1 좌표. 화면·출력 크기에 맞춰 변환.
- OCR 상태: `pending`, `processing`, `succeeded`, `empty`, `failed`. 빈 결과·실패는 직접 확인하기 전까지 다음 단계 차단.
- 바코드 상태: `pending`, `processing`, `succeeded`, `failed`. 코드가 없는 사진은 빈 목록으로 성공한다. 탐지 실패는 재시도하거나 직접 확인해야 다음 단계로 진행한다.
- 바코드 영역: 좌상단 기준 0~1 좌표. 각 방향으로 최소 2px 또는 영역 크기의 2%만큼 여유를 더한다. 1차원 바코드의 짧은 축은 15%로 늘려 비스듬한 막대 끝부분을 덮는다. 기존 개인정보 가림과 함께 표시·합성한다.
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

iOS 줄무늬 보완 탐지의 합성 회귀 테스트는 Mac에서 실행한다. 빈 문서·일반 글자·표의 오탐, 단일·복수·촘촘한 코드와 좌상단 좌표를 확인한다. 실제 문서나 바코드 값은 테스트에 포함하지 않는다.

```sh
# app/에서 실행
xcrun --sdk macosx swiftc -O modules/document-barcodes/ios/BarcodeStripes.swift modules/document-barcodes/tests/BarcodeStripesTests.swift -o /tmp/hospital-chaebi-barcode-tests
/tmp/hospital-chaebi-barcode-tests
```

기기 확인:

- 1장·여러 장 촬영, 회전 후 가림 위치, 한국어 인식, 수정 후 재진입.
- 앨범: 사진 선택기가 바로 열리고 선택 후 보정본이 먼저 표시되는지 확인. 취소 시 기존 페이지 유지, 총 5장 제한, 촬영과 앨범 추가 혼용.
- Android 촬영 필터: 제공되는 컬러 필터의 배경 밝기와 손글씨·형광펜·체크표시 비교. 흑백 필터의 색상 손실 확인.
- 앨범의 비스듬한 문서: 원본·보정본의 메모·색상·체크표시와 가림 위치 비교. 범위 수정·수정 취소·원본 사용·사진 교체·처리 중 뒤로 가기.
- 방향: 가로·세로 문서 각각 정방향·90도·180도·270도, 글자 없는 사진. 자동 회전 후 개인정보·코드 가림 위치, 수동 회전·원본 보기·회전 중 화면 종료.
- 문서 없는 사진·문자 캡처·이미 스캔한 사진: 자동 테두리가 적절하지 않으면 원본 유지.
- QR·1차원 바코드·여러 코드·코드 없는 사진. 개인정보와 코드 영역이 모두 검게 합성되는지 확인.
- 코드 가림 삭제·수동 추가 후 재진입, 탐지 실패 후 재시도·직접 확인.
- 네트워크를 끈 상태에서 앨범 사진의 기기 내 탐지 확인.
- 촬영 취소, 전송 실패·재시도, 완료·취소 후 파일 삭제.

작거나 흐린 코드, 일부가 잘린 코드는 탐지되지 않을 수 있다. 자동 가림에서 누락된 개인정보·코드는 직접 추가한다.
