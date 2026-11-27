# 카카오톡 일정 공유 (iOS)

일정 상세에서 일정 한 건을 카카오톡으로 보내는 기능이다. 카카오톡 공유는 iOS 기준으로 개발하며 Android는 팀 합의에 따라 이번 범위에서 제외한다.

## 1. 현재 상태

### 실제로 확인한 것 (2026-11-27)

| 항목 | 내용 |
| --- | --- |
| 기기 | iPhone 12 Pro, iOS 18.7.8, 카카오톡 설치·로그인 상태 |
| 빌드 | Debug 개발 빌드(expo-dev-client), 개인 개발용 번들 ID, 네트워크 검사기 끈 상태(3.4절) |
| 결과 | 공유 미리보기 → 카카오톡 열기 → 대화방 선택 → 전송 성공. 받은 메시지가 미리보기 문구와 같음 |

### 아직 확인하지 않은 것

- 릴리즈 빌드, 다른 iPhone·iOS 버전
- 안내문 일정과 직접 입력 일정 각각의 공유, 병원·장소 포함 켜기
- ‘확인 필요’ 일정의 ‘일정 확인하기’, 카카오톡 미설치 시 문구 복사, 공유 취소
- 공식 번들 ID(`kr.ac.smu.team4.hospitalchaebi`)로 만든 빌드

## 2. 동작 방식

- 공유 문구는 `병원 일정 / 날짜 / 시간`이다. 병원·장소는 미리보기에서 사용자가 켰을 때만 넣는다. 직접 입력 일정의 이름·메모와 안내문 원문·준비사항은 넣지 않는다.
- 날짜가 없거나 날짜·시간이 ‘확인 필요’이면 공유 대신 ‘일정 확인하기’를 보여 준다.
- 카카오 iOS SDK 2.30.0의 텍스트 템플릿으로 보내며, 메시지에는 ‘병원채비 소개’ 버튼이 붙는다. 버튼은 `EXPO_PUBLIC_KAKAO_SHARE_INTRO_URL` 페이지를 연다.
- 카카오톡을 열 수 없으면 메시지 복사를 제공한다.

| 바꿀 것 | 위치 | 반영 방법 |
| --- | --- | --- |
| 문구 내용 | `app/src/features/share/scheduleShareMessage.ts` (테스트: `__tests__/scheduleShareMessage.test.ts`) | Metro 재시작 |
| 미리보기 화면 | `app/src/features/share/ShareSchedule.tsx` | Metro 재시작 |
| 버튼 문구, 템플릿 종류 | `app/modules/kakao-share/ios/KakaoShareModule.swift` | 네이티브 재빌드 |
| 앱 키, 소개 링크 | `app/.env.local` | Metro를 `--clear`로 재시작 |
| 앱 이름·아이콘, 허용 번들 ID, 링크 도메인 | 카카오디벨로퍼스 콘솔 | 콘솔에서 저장 |

이미 보낸 메시지는 앱에서 고칠 수 없다. 메시지 안의 소개 링크도 보낼 때의 주소로 고정된다.

## 3. 팀원 실기기 테스트 (Mac + iPhone)

### 3.1 준비물

- Mac, Xcode, Xcode에 로그인한 본인 Apple ID
- USB로 연결할 iPhone, 카카오톡 설치·로그인
- 카카오 앱 관리자(최미나)에게 받을 것: **네이티브 앱 키**, **소개 페이지 주소**
- 카카오 앱 관리자에게 요청할 것: 본인 개발용 번들 ID를 카카오 콘솔에 추가 (3.2절)

네이티브 앱 키는 단톡방·노션·GitHub에 올리지 않고 개별로 주고받는다.

### 3.2 개발용 번들 ID 정하기

공식 번들 ID `kr.ac.smu.team4.hospitalchaebi`는 이미 다른 Apple 개발자 팀에 등록되어 있어, 개인 Apple ID로 서명하면 아래 오류가 난다.

```
Failed Registering Bundle Identifier: The app identifier "kr.ac.smu.team4.hospitalchaebi"
cannot be registered to your development team because it is not available.
```

본인 전용 번들 ID를 정해 `app/app.json`의 `ios.bundleIdentifier`를 **로컬에서만** 바꾼다. 예: `kr.ac.smu.team4.hospitalchaebi.<이름>`. 이 변경은 커밋하지 않는다. 이미 Xcode에서 쓰던 개인 번들 ID가 있으면 같은 값을 쓴다.

카카오 앱 관리자에게 이 번들 ID를 보내 카카오 콘솔(앱 → 플랫폼 키 → 네이티브 앱 키 → iOS 번들 ID)에 추가해 달라고 요청한다. 기존에 등록된 번들 ID는 지우지 않는다.

### 3.3 `app/.env.local` 작성

`app/.env.example`을 참고해 아래 두 줄을 추가한다. `=` 앞뒤에 공백·따옴표를 넣지 않는다. 이 파일은 `.gitignore`에 포함되어 커밋되지 않는다.

```
EXPO_PUBLIC_KAKAO_NATIVE_APP_KEY=전달받은_네이티브_앱_키
EXPO_PUBLIC_KAKAO_SHARE_INTRO_URL=https://전달받은_소개_페이지
```

### 3.4 빌드 (네트워크 검사기 끄기 포함)

```bash
git switch main && git pull
cd app
npm ci
npx expo prebuild --platform ios        # 3.2에서 바꾼 번들 ID를 ios/에 반영
```

`app/ios/Podfile.properties.json`에서 아래 값을 `false`로 바꾼다.

```
"EX_DEV_CLIENT_NETWORK_INSPECTOR": "false",
```

```bash
cd ios && EX_DEV_CLIENT_NETWORK_INSPECTOR=false pod install && cd ..
npm run ios:device                       # 연결된 iPhone 선택
```

- **네트워크 검사기를 끄지 않으면 ‘카카오톡 열기’를 누르는 순간 앱이 꺼진다.** 원인은 4.1절에 있다.
- `app/ios/`는 Git에 포함되지 않는 생성 폴더다. 위 변경은 본인 컴퓨터에만 남는다.
- `npx expo prebuild --clean`을 다시 하면 `Podfile.properties.json`이 `true`로 돌아가므로 3.4절을 다시 한다.
- 첫 빌드는 오래 걸린다. 빌드하는 동안 iPhone 잠금을 풀어 둔다. 설치 후 ‘신뢰할 수 없는 개발자’가 나오면 iPhone 설정 → 일반 → VPN 및 기기 관리에서 본인 개발자 계정을 신뢰한다.

### 3.5 개발 서버 연결

`npm run ios:device`를 실행한 터미널을 닫지 않는다. 이 터미널이 Metro 서버다.

1. 앱의 ‘Finding Dev Servers’ 화면에서 로컬 네트워크 허용 팝업이 뜨면 허용한다. 팝업이 없으면 ‘I was not prompted’를 누른다.
2. ‘Searching for development servers…’가 계속 돌면 자동 검색이 막힌 네트워크다. **Enter URL manually**에 `http://<Mac IP>:8081`을 입력한다. Mac IP는 터미널에서 `ipconfig getifaddr en0`로 확인한다.
3. iPhone과 Mac은 같은 Wi-Fi에 연결한다. VPN은 끈다.

`.env.local`을 바꾼 뒤에는 Metro를 끄고 `npx expo start --dev-client --clear`로 다시 시작한다.

### 3.6 확인 체크리스트

- [ ] 일정 상세에 ‘카카오톡으로 일정 공유’ 버튼이 보인다 (날짜·시간이 있는 일정)
- [ ] 미리보기 기본 문구에 날짜·시간만 있고, ‘병원·장소 포함’을 켜면 장소 줄이 추가된다
- [ ] ‘카카오톡 열기’ → 대화방 선택 → 전송이 된다
- [ ] 받은 메시지가 미리보기 문구와 같다
- [ ] 직접 입력 일정의 이름·메모가 메시지에 없다
- [ ] ‘확인 필요’ 일정은 공유 대신 ‘일정 확인하기’가 뜬다
- [ ] 미리보기에서 ‘닫기’를 누르면 카카오톡이 열리지 않는다

결과와 기기·iOS 버전을 개발일지나 테스트 결과 문서에 남긴다.

## 4. 문제 해결

### 4.1 ‘카카오톡 열기’를 누르면 앱이 바로 꺼진다

Debug 개발 빌드에서 expo-dev-launcher의 네트워크 검사기(`DevLauncherNetworkInterceptor`)가 모든 네트워크 요청을 가로챈다. 카카오 SDK가 공유 메시지를 업로드할 때, 가로챈 요청의 진행 콜백이 카카오 SDK의 Alamofire 5.12.2에 다른 큐에서 전달되어 Alamofire의 큐 검사(`dispatch_assert_queue`)에 걸려 앱이 종료된다. 크래시 기록의 실패 지점은 `Session.request(for:)`이고 그 아래에 `ExpoRequestInterceptorProtocol`이 있다.

해결: 3.4절처럼 네트워크 검사기를 끄고 다시 빌드한다. 이 검사기는 `#if DEBUG && EX_DEV_CLIENT_NETWORK_INSPECTOR` 조건에서만 들어가므로 릴리즈 빌드에는 포함되지 않는다(코드 기준, 릴리즈 빌드 실행은 미확인). 대신 개발 중 Metro의 네트워크 요청 보기 기능은 쓸 수 없다.

### 4.2 ‘이 빌드에서 카카오톡을 열 수 없어요’

`.env.local`의 앱 키나 소개 주소가 비어 있거나, 소개 주소가 `https://`로 시작하지 않거나, `.env.local`을 바꾼 뒤 Metro를 다시 시작하지 않은 경우다. 키는 카카오 콘솔의 **네이티브 앱 키**를 쓴다(REST API 키·JavaScript 키가 아님). 이번에 확인한 키는 영문·숫자 32자였다.

### 4.3 서명 오류 ‘cannot be registered to your development team’

3.2절의 개인 개발용 번들 ID를 쓴다. `app.json`만 바꾸고 `ios/`를 다시 만들지 않으면 이전 ID가 남으므로 `npx expo prebuild --platform ios`를 한다.

### 4.4 크래시 기록 받기

iPhone을 USB로 연결하고 아래를 실행하면 기기의 크래시 기록(`app-날짜.ips`)을 Mac으로 가져온다.

```bash
xcrun devicectl list devices                     # Identifier(UDID) 확인
xcrun devicectl device copy from --device <UDID> \
  --domain-type systemCrashLogs --source / --destination ~/Desktop/crashlogs
```

## 5. 남은 일

- 팀 전체 적용: `expo-build-properties`(58.x)의 `ios.networkInspector: false`를 `app.json`에 넣으면 prebuild할 때 3.4절 설정이 자동으로 들어간다. 패키지 추가가 필요해 팀 확인 후 적용한다.
- 최종 시연 빌드: 공식 번들 ID를 카카오 콘솔에 추가하고, 빌드 담당자에게 앱 키를 전달한다. 릴리즈 빌드에서 공유를 다시 확인한다.
- 정식 소개 페이지 주소 확정. 현재는 테스트용 노션 공개 페이지다.
- 카카오 앱 아이콘 등록 (현재 기본 ‘APP’ 아이콘).
- 메시지에 진료과·검사명을 넣을지 팀 결정 (현재는 개인정보 최소화를 위해 넣지 않음).
