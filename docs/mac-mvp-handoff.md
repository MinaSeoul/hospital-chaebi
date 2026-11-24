# Mac·iPhone MVP 검증 인수인계

대상 브랜치: `feature/server-ocr-vision-integration`

## 현재 확인된 범위

- Linux Python 3.11 서버 오프라인 테스트 217개 통과, pip check 및 압축 해제한 서버 ZIP 검사 통과.
- 앱 테스트 57개·타입 검사·Android JavaScript 번들 생성 통과. APK/IPA 생성 및 실기기 전체 흐름은 미검증.
- 실제 합성 PNG 2장의 Blob 저장 → Azure Layout OCR → Vision → VisitPlan 저장·GET 조회가 성공했고 POST/GET 결과가 일치했다.
- 위 실제 Azure 시험은 동일 병원 통합 제한을 추가하기 전의 결과다. 이후 방법 A와 앱 안내 연결은 합성 응답으로 검증했다. 해당 수정 뒤 실제 Azure 재시험은 하지 않았다.
- iPhone Safari에서 Windows PC의 `/health` 접근은 성공했다. Nitro OCR을 포함한 iPhone 개발 빌드는 아직 설치하지 않았다.

## 작업 공간 준비

기존 Mac 작업을 덮어쓰지 말고 전용 clone 또는 별도 작업 공간에서 대상 브랜치를 확인한다. 검증 과정에서 main 병합·의존성 일괄 업데이트·배포는 하지 않는다.

현재 앱 설정에는 `expo-dev-client`, Nitro OCR, 한국어 Android 모델 설정, iOS 호환 패치가 이미 들어 있다. Expo Go를 전체 흐름 검증에 사용하지 않는다. EAS 프로젝트 설정은 아직 없으며 아래 경로는 Mac의 로컬 Xcode 빌드다.

## Mac·iPhone 개발 빌드

1. 프로젝트의 Expo SDK 58 / React Native 0.88.1을 지원하는 Xcode, Command Line Tools, Node와 CocoaPods 환경을 확인한다.
2. iPhone을 USB로 연결하고 신뢰를 허용한다. Xcode의 서명 계정·개발 팀과 대상 기기를 선택한다. 필요하면 iPhone의 개발자 모드를 활성화한다.
3. 앱 폴더에서 기존 잠금 파일과 스크립트를 사용한다.

```bash
cd app
npm ci
npm run typecheck
npm test
npm run ios:device
```

`npm ci`의 기존 postinstall은 patch-package를 실행한다. `npm run ios:device`는 `expo run:ios --device`다. 생성된 네이티브 폴더가 없으면 Expo가 prebuild를 수행한다. 서명·네이티브 컴파일 오류가 나면 오류 단계와 최소 수정안을 먼저 공유하고 대규모 설정 변경이나 패키지 업데이트는 하지 않는다.

로컬 Xcode 빌드는 무료 Apple 계정의 개발 서명 경로를 사용할 수 있다. 조직의 기존 번들 ID 서명 권한과 기기 등록 상태에 따라 추가 설정이 필요할 수 있다. 클라우드 EAS 실기기 빌드는 별도의 Apple Developer 팀 권한·설정이 필요한 다른 경로다.

## 환경설정 및 서버

앱의 실제 설정은 `app/.env.local`에 두며 Git에 추가하지 않는다.

- `EXPO_PUBLIC_API_BASE_URL`: iPhone에서 접근 가능한 서버 PC의 현재 LAN 주소와 포트. iPhone의 localhost를 PC 주소로 사용하지 않는다.
- `EXPO_PUBLIC_API_KEY`: 서버 `API_KEY`와 일치시킨다. 값은 터미널·채팅·스크린샷에 노출하지 않는다.
- `EXPO_PUBLIC_USE_MOCK`: 실제 서버 시험에서는 false로 설정한다.

Azure 비밀키나 Blob 연결 문자열을 앱에 넣지 않는다. 앱 설정은 번들에 포함된다. 서버의 실제 `.env`를 저장소나 인수인계 첨부물로 공유하지 않는다.

서버 담당자가 합의한 서버를 실행하고 iPhone Safari에서 `/health`를 먼저 확인한다. 서버를 Mac에서 실행할 경우 Python 3.11 가상환경에서 저장소 루트 기준으로 다음 명령을 사용한다.

```bash
python -m pip install -r requirements.txt -r server/requirements-dev.txt
python -m pip check
python -B tools/run_offline_checks.py
python -m uvicorn server.main:app --host 0.0.0.0 --port 8000 --env-file server/.env
```

서버 환경변수 이름: `API_KEY`, `BLOB_CONNECTION_STRING`, `DI_ENDPOINT`, `DI_KEY`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_KEY`, `AZURE_OPENAI_DEPLOYMENT`.

주의: 현재 Windows에 띄운 임시 접속 확인 서버는 OCR·Vision POST를 503으로 차단한다. 이 임시 런처는 Git 제외 대상이며 인수인계 소스에 들어 있지 않다. 실제 시험은 서버 담당자와 정식 서버 기동·접근 허용을 확인한 뒤 진행한다.

## 실기기 확인 요청

실제 개인정보가 없는 합성 안내문 한 장으로 정상 흐름을 최소 1회 확인한다. 추가 유료 재시험은 먼저 합의한다.

1. 카메라 촬영 또는 기존 이미지 선택.
2. Nitro OCR이 실제 동작하여 가림 후보를 생성하는지 확인. 수동 가림 대체만 성공한 경우 자동 가림 성공으로 보고하지 않는다.
3. 가림 확인·수정 후 업로드. 이름·등록번호 등이 남지 않았는지 확인한다.
4. 문서 업로드 → OCR → 계획 생성 → 저장 결과 조회 → 결과 화면 표시.
5. 날짜·예약/접수/도착 시각·장소·준비사항·확인 필요 표시를 원문과 대조한다. 후보 데이터가 없는 확정값으로 바뀌지 않는지 확인한다.
6. 일정 수정·저장 후 다시 열어 유지되는지 확인한다.
7. 뒤로 가기·취소·문서 나누어 선택 흐름을 확인한다. 유료 API가 자동 재전송되지 않아야 한다.

실기기 설치·권한·촬영·한국어 OCR·가림·전송·결과 표시·일정 수정의 각 성공/실패와 기기/iOS 버전을 공유한다. 실패 시 단계, HTTP 상태와 error_code, 비밀정보를 제거한 로그만 공유한다.

## 병원 오류 및 비용 주의

- 같은 병원으로 확인된 문서만 통합한다. 병원명 누락·불확실·다른 지점/병원은 임의 통합하지 않는다.
- `hospital_mismatch`(422): “서로 다른 병원의 안내문이 포함되어 있어. 병원별로 나누어 보내줘.”
- `hospital_unconfirmed`(422): “병원명을 확인하기 어려워. 안내문을 한 장씩 보내줘.”
- 위 오류와 409·410·기타 422는 합성 테스트를 우선 사용하고 실제 Azure를 반복 호출하지 않는다.
- 동일 요청의 거절 결과는 저장하여 재호출을 막는다. 개별 문서 요청이나 문서 구성·순서 변경은 별도 요청이므로 추가 Vision 비용이 생길 수 있다. 서버가 오류 뒤 자동 분할하지 않는다.
- 과거에 생성한 혼합 병원 계획과 기기 캐시는 자동 정정되지 않는다. 이전 혼합 계획을 시연 결과로 재사용하지 않는다.

웹은 Nitro OCR과 네이티브 가림 파일 저장의 전체 대체 검증 환경이 아니다. PC 웹/JavaScript 번들 성공을 iPhone 실기기 성공으로 기록하지 않는다.

## 이번 전달에서 제외할 것

`.env`·`.env.local`, API 키·연결 문자열, 실제 시험에 사용한 첨부 PNG, `data/`의 실제 Azure 출력·로그·스크린샷, APK/IPA·빌드 캐시·node_modules는 업로드하지 않는다. 저장소에 이미 공유된 합성 fixture는 기존 오프라인 테스트를 위해 유지한다.

이 문서는 검증 요청서이며 운영 배포·main 병합·무제한 유료 호출 승인을 의미하지 않는다.
