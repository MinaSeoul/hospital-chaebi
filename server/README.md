# 병원채비 서버 API — OCR·Vision 통합

## 현재 기준 (2026-12-01)

소스 후보 `e9bda5f`의 main에는 문서 업로드·Layout OCR·Vision·원문 검증·예약 통합·부분 실패 복구·TTS/STT 서버 API·기기 접근 분리가 병합되어 있습니다. 현재 배포 SHA·설치 앱 빌드·실기기 수용 상태는 [통합 후보 기록](../docs/releases/2026-12-01-integration-candidate.md)에서 별도로 관리합니다. 아래 과거 작업 기록의 ‘미배포’는 기록 당시 상태이며 현재 배포 여부의 증명이 아닙니다.

- 앱 제공 음성은 Azure TTS 읽어주기와 기기 TTS 대체입니다. STT는 서버 API만 구현했고 앱 녹음·음성 질문과 `/api/ask`는 미구현입니다.
- Custom Neural 응답 변환은 있지만 실제 모델 학습·호출 연결은 별도입니다. 쉬운 설명 전환과 평가 C 추가 규칙도 완료로 주장하지 않습니다.
- 30일 조회 만료, 마지막 수정 후 31일 초과 Blob 삭제 규칙, 소프트 삭제 보존은 서로 다른 정책입니다. 삭제 규칙 활성화 기록과 실제 삭제 검증을 구분합니다.
- 기기 토큰을 사용하는 복구·A/B 접근 검증 방법: [검증 도구 안내](../docs/device-probes.md).

12/1 후속 확인: 사용자가 `REQUIRE_DEVICE_TOKEN=true` 적용을 보고했고 실제 서버의 문서·이미지·일정 A/B/무토큰 조회 9개, 이미지 캐시 헤더·타 기기/무토큰 일정 생성 차단 3개가 통과했습니다. 가상 안내 1장 OCR·일정 생성도 200을 확인했습니다. Azure 제공 화면으로 두 삭제 규칙의 31일 조건·경로/태그, Blob soft delete 31일·컨테이너 7일도 확인했습니다. 실제 자동 삭제 실행·작업 상태/만료 조회·실기기 수용은 별도입니다. 증빙과 Windows 연결 오류 재확인 내역은 위 후보 기록을 따릅니다.

저장소 루트에서 실행합니다. Azure 대상 환경은 Linux / Python 3.11이며, 이 통합 작업의 로컬 검증 환경은 Python 3.11.9입니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -r server/requirements-dev.txt
$env:API_KEY = '<로컬에서 정한 키>'
$env:CORS_ORIGINS = 'http://localhost:8081'
.\.venv\Scripts\python.exe -m uvicorn server.main:app --host 0.0.0.0 --port 8000 --reload
```

`/health`는 인증 없이 `{"status":"ok"}`를 반환합니다.
`/api/*`는 `X-API-Key`가 필요하고 앱은 `X-Device-Token`도 보냅니다. `REQUIRE_DEVICE_TOKEN=true`이면 토큰 필수이며 구형 무소유 예시도 차단됩니다. 기본 false에서 `/api/plans/EX_NORMAL_001`은 API 키로 조회할 수 있습니다.
키가 없거나 틀리면 401, 결과 ID가 없으면 404, 서버 키 미설정·예시 파일 로드/검증 실패는 500입니다.
오류 본문은 `error_code`, `message`, `detail`로 구성됩니다.

환경변수는 프로세스 환경에서 읽습니다. `.env` 파일은 자동으로 로드하지 않습니다.
`API_KEY`와 `CORS_ORIGINS` 변경 후 서버를 재시작해야 합니다.
`CORS_ORIGINS`는 허용할 웹 origin의 쉼표 구분 목록이며 기본값은 비어 있습니다.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s server/tests -v
```

## Expo 연결

앱 환경변수에 서버 기본 주소, 동일한 키, 목 사용 해제를 설정합니다.
기본 주소 끝에 `/api`를 붙이지 않습니다. 실기기에서는 PC에 접근 가능한 주소를 사용합니다.

```dotenv
EXPO_PUBLIC_API_BASE_URL=https://hospitalchaebi-api-e7d0g9e4g2g7fjh8.koreacentral-01.azurewebsites.net
EXPO_PUBLIC_API_KEY=<API_KEY와 동일한 값>
EXPO_PUBLIC_USE_MOCK=false
```

## Azure 배포 패키지

배포 루트는 저장소 루트 `hospital-chaebi/`입니다. ZIP으로 전달할 때는 이 폴더의 내용이 ZIP 루트에 오도록 구성하며, 바깥에 `hospital-chaebi/` 폴더를 한 겹 더 넣지 않습니다.
루트 `requirements.txt`가 `server/requirements.txt`를 참조하므로 의존성 목록을 복제하거나 파일을 옮길 필요가 없습니다.

```text
<배포 루트>/
  requirements.txt       # -r server/requirements.txt
  server/                # main.py, requirements.txt, routers/, schemas/, services/
  schema/examples/EX_NORMAL_001_v1_final_evidence_review.json
```

웹앱 `hospitalchaebi-api`의 런타임은 Linux / Python 3.11로 유지하고, 시작 명령은 다음으로 설정합니다.

```bash
python -m uvicorn server.main:app --host 0.0.0.0 --port 8000
```

App Service 환경변수:

| 이름 | 설정 |
| --- | --- |
| `SCM_DO_BUILD_DURING_DEPLOYMENT` | 소스 원격 빌드 시 `true` |
| `API_KEY` | 필수. 앱이 보내는 `X-API-Key`와 동일한 값 |
| `CORS_ORIGINS` | 선택. Expo 웹을 사용할 때 실제 origin을 쉼표로 구분 |
| `PLAN_EXAMPLE_PATH` | 기본 배포 구조에서는 미설정. 파일 위치를 바꾼 경우에만 절대 경로 지정 |

기본 경로는 Python 파일 위치 기준이므로 실행 디렉터리에 의존하지 않습니다.
예시 JSON은 기존 `schema/examples/` 파일을 그대로 포함합니다. 실행 경로를 `/home/site/wwwroot`로 고정하지 않습니다.
`server/`만 단독 배포하면 예시 JSON이 누락되므로 위 구조를 유지해야 합니다.
배포 패키지에 `.venv/`, `.git/`, 실제 키를 담은 `.env` 파일은 포함하지 않습니다.
`/health`와 기존 예시 GET은 Azure 서비스 설정 없이 동작합니다(예시 조회의 토큰 정책은 위 설명 참고). 실제 문서·계획 API는 아래 환경변수가 필요합니다. Speech 서버 모듈도 현재 배포 패키지에 포함되며 실제 TTS/STT 호출에는 각각의 환경 설정·의존성이 필요합니다.

## GitHub Actions 배포

`.github/workflows/deploy-api.yml`은 `main`에 서버·예시 JSON·의존성·워크플로 변경이 push되거나 `main`에서 수동 실행되면 기존 웹앱에 배포합니다.
워크플로를 반영한 push부터 자동 실행될 수 있으므로 반영 전에 검토합니다.

Ubuntu / Python 3.11에서 의존성을 설치하고 API 테스트를 실행한 후, `tools/package_api.py`의 `RUNTIME_FILES` 명시적 목록만 ZIP으로 만듭니다. 파일 수는 패키지 검증 결과를 따릅니다.
ZIP을 별도 폴더에 풀어 원본 바이트 일치, requirements 상대 참조, 모듈 import, 예시 조회와 전체 오프라인 파이프라인을 검증하며, 실패하면 Azure 로그인·배포로 진행하지 않습니다.
모바일 `app/`, 환경변수 파일, 가상환경, 캐시, 테스트, 문서는 ZIP에 포함하지 않습니다.
새 런타임 모듈이 생기면 `tools/package_api.py`의 `RUNTIME_FILES`도 갱신해야 합니다.

인증은 `azure/login`의 OIDC를 사용하며 Repository variables `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`를 참조합니다.
사용자 할당 관리 ID에 `main` 브랜치용 페더레이션 자격 증명과 웹앱 권한이 필요합니다.
GitHub Environment는 지정하지 않으므로 OIDC subject가 Environment 기준으로 바뀌지 않습니다.
클라이언트 비밀키나 publish profile은 사용하지 않으며 SCM 기본 인증을 활성화하지 않습니다.

`azure/webapps-deploy`로 소스 ZIP을 전달하고 Azure Oryx가 런타임 의존성을 설치합니다.
기존 `SCM_DO_BUILD_DURING_DEPLOYMENT=true`, `API_KEY`, Linux / Python 3.11 설정을 유지해야 합니다.
`API_KEY`는 Azure에만 보관하고 워크플로에 전달하지 않습니다. 패키지 검증에는 실행 중 생성한 임시 키를 사용합니다.

업로드·OCR·Vision·결과 저장·조회는 현재 main에 병합되어 있습니다. Azure 배포 여부는 성공한 Actions 실행 SHA·링크로 확인하며, main 병합이나 `/health` 성공만으로 배포 버전 일치를 확정하지 않습니다.


## 통합 출처와 변경 범위

- 기준 main: `500fe2601cfdd3d756152a910961686a40295f59`
- OCR: `39c151b6671d3031b5259e0ac2f5761a39a97fd2`의 문서 라우터, Blob, Layout 호출/변환, 테스트와 합성 fixture를 재사용했습니다.
- Vision PR #6: fetch 후 최신 `2c958d054fd4c6dc73f73dd49f806c0cee362180`의 실제 Vision, Plan API/스키마/저장소/테스트를 재사용했습니다.
- 기존 업로드 초안 `87ba75f` 대신 최신 OCR의 save_document/load_document/load_upload를 보존했습니다.
- 앱, 네이티브 설정, Speech 서버 구현은 가져오지 않았습니다. 기존 main의 앱·일정·알림·달력 코드는 변경하지 않았습니다.
- 추가 안전 처리: 원문 검증, fallback 근거, 입력 상태/이미지 검증, 중복 비용 방지, 네트워크 차단 테스트, ZIP 검사입니다.

## 무료 오프라인 검증

Python 3.11 환경에서 저장소 루트 기준으로 실행합니다. 실제 Azure 자격증명은 필요 없습니다.

```sh
python -m pip install -r requirements.txt -r server/requirements-dev.txt
python -m pip check
python -B tools/run_offline_checks.py
python -B tools/package_api.py --output data/build/hospitalchaebi-api.zip
```

실제 PNG → JPEG 정규화 → 기존 Layout 응답 변환 → 메모리 Blob의 문서 저장/조회 → 실제 Vision 메시지 생성 → 저장된 응답 역직렬화 → 실제 VisitPlan 검증 → 결과 저장 → GET 왕복을 검사합니다. 반복 업로드/계획 요청도 같은 결과를 재사용하는지 검사합니다.

외부 경계만 대체합니다: Azure Layout 호출, SDK chat.completions.create 응답, Blob 컨테이너. Vision 해석기, 메시지 작성, 값 검증, 라우터, 저장/조회 구현은 실제 코드입니다. 테스트 실행기는 외부 DNS/소켓을 차단하고 실제 환경의 서비스 자격증명 변수를 지웁니다.

`server/tests/fixtures/vision_chat_completion.synthetic.json`은 기존 테스트 데이터로 만든 **합성 응답**이며 실제 Azure 호출 기록이 아닙니다. 저장소에 실제 녹화 응답이 없으므로 이를 실제 응답으로 가장하지 않았습니다. 실제 응답 재생 검증은 팀원이 비식별화된 기존 응답을 제공하면 추가해야 합니다.

Windows에서 asyncio wakeup-pipe 생성의 일시적 WinError 10014만 최대 20회 재시도합니다. 외부 API 재시도나 실패 테스트 건너뛰기는 없습니다. 재시도 횟수와 외부 네트워크 시도 횟수를 출력합니다. Linux CI에서는 이 Windows 분기가 사용되지 않습니다.

## 읽어주기 (TTS)

`POST /api/speech/tts`: JSON `{ "text": "...", "rate": "slow" | "normal" | "fast", "voice": "female" | "male" }`와 `X-API-Key` 전달. 응답은 `audio/mpeg`(mp3, 24kHz·48kbps 모노).

| 항목 | 내용 |
| --- | --- |
| `text` | 필수. 앞뒤 공백 제거 후 1~500자 |
| `rate` | 기본 `normal`. SSML prosody로 `slow` -30%, `normal` -15%, `fast` 0% (Speech Studio 기준 x0.7, x0.85, x1). 어르신 대상이라 기본도 느리게 읽는다 |
| `voice` | 기본 `female` |
| `SPEECH_KEY`, `SPEECH_REGION` | STT와 같은 값. `STT_PROVIDER`와 상관없이 TTS는 Azure를 사용 |
| `TTS_VOICE_FEMALE`, `TTS_VOICE_MALE` | 기본 `ko-KR-JiMinNeural`, `ko-KR-GookMinNeural`. Azure 신경망 음성 이름 형식(`ko-KR-…Neural`)만 허용 |

같은 문장·목소리·속도는 서버 메모리에 보관한 mp3를 다시 보낸다(최대 256개·32MB, 재시작 시 비움). 캐시 키는 해시로만 보관하며, 실패한 결과는 보관하지 않는다.
응답 헤더 `X-TTS-Cache`(`hit`/`miss`), `X-TTS-Voice`. 문장에 일정 정보가 들어가므로 `Cache-Control: no-store`.

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/speech/tts -H "X-API-Key: <API_KEY>" -H "Content-Type: application/json" -d "{\"text\":\"내일 오전 9시에 채혈실로 가세요.\"}" -o speech.mp3
```

실패 시 `error_code`, `message`, `detail`을 반환한다. 앱은 200이 아니면 기기 음성으로 대체한다.

| HTTP | `error_code` | 상황 |
| --- | --- | --- |
| 400 | `text_required`, `invalid_rate`, `invalid_voice` | 빈 문장, 지원하지 않는 속도·목소리 |
| 413 | `text_too_long` | 500자 초과 |
| 429 | `tts_quota_exceeded` | Azure 사용량 한도 초과(무료 등급 소진 포함) |
| 502 | `tts_failed` | Azure 합성 실패·취소 |
| 503 | `tts_not_configured`, `tts_dependency_missing` | 키·지역·목소리 설정 누락, Azure 인증 실패, SDK 미설치 |
| 504 | `tts_timeout` | 30초 초과 |

`TTS_VOICE_FEMALE`·`TTS_VOICE_MALE`은 선택 항목이라 `.env.example`에 없다. 목소리를 바꿀 때만 `.env` 또는 App Service 환경 변수에 추가한다.

### 앱에서 듣기

듣기 화면(`app/src/app/result/[planId]/read.tsx`)은 서버 음성을 먼저 쓰고, 안 되면 기기 음성(`expo-speech`)으로 읽는다.

| 상황 | 동작 |
| --- | --- |
| 200 | Azure 음성 재생. 여성·남성, 천천히·보통·빠르게 선택 가능 |
| 5초 안에 응답 없음, 네트워크 오류, 502, 504 | 그 문장만 기기 음성. 다음 문장은 다시 서버 음성 시도 |
| 401, 429, 503, `EXPO_PUBLIC_API_BASE_URL` 없음 | 화면을 나갈 때까지 기기 음성만 사용. 여성·남성 버튼 대신 "휴대폰 기본 음성으로 읽어요" 표시 |

- 읽는 중에 속도·목소리를 바꾸면 지금 문장을 새 설정으로 처음부터 다시 읽는다.
- 기기 음성은 휴대폰에 있는 한국어 기본 음성을 쓴다. 고음질(향상된) 한국어 음성을 내려받은 휴대폰은 그 음성을 쓴다. 남성 음성은 고를 수 없다.
- mp3 재생에 `expo-audio`를 쓰므로 처음 받았을 때 개발 빌드를 다시 설치한다.

실기기 확인: API 서버를 `--host 0.0.0.0`으로 실행하고 `app/.env.local`에 아래처럼 지정한다. `EXPO_PUBLIC_USE_MOCK=true`면 일정은 예시 데이터를 쓰고 음성만 서버로 보낸다. 값을 바꾼 뒤 `npx expo start --dev-client --clear`로 Metro를 다시 시작한다.

```dotenv
EXPO_PUBLIC_API_BASE_URL=http://<PC의 같은 네트워크 IP>:8000
EXPO_PUBLIC_API_KEY=<서버 API_KEY와 같은 값>
EXPO_PUBLIC_USE_MOCK=true
```

## 상태·원문 검증 정책

- 전체 OCR 실패, OCR 없는 실패 페이지, 이미지 누락/식별 불일치는 Vision 호출 전에 409로 중단합니다. 부분 결과를 조용히 누락하지 않습니다.
- 모든 페이지의 OCR과 이미지가 있고 일부 변환이 partial이면 진행하되 그 페이지에서 확정된 값은 확인 필요로 낮춥니다.
- Blob 서비스 오류는 503, 미존재 문서는 404입니다. 오류에 키·이미지·원문·공급자 메시지를 포함하지 않습니다.
- line/table_cell뿐 아니라 paragraph/content fallback도 Vision 근거로 보존합니다.
- 체크박스는 텍스트 근거가 아닙니다. 체크 후보는 선택된 상태·신뢰도와 선택지 원문을 함께 확인합니다.
- OCR의 낮은 단어·선택표시 점수는 근거 위치와 연결해 해당 항목만 확인 대상으로 둡니다. 부분 실패, 알 수 없는 경고, 위치 연결이 없는 경고는 페이지 전체에 적용합니다.
- 병원명 등이 다른 위치에 선명하게 반복되면 모델이 함께 인용한 근거로 전체 값을 확인합니다. 인용하지 않은 원문이나 지점명 일부만으로 값을 확정하지 않습니다. 모델이 모호하다고 판정한 값도 확인 대상으로 남깁니다.
- 인쇄 시각을 둘러싼 원·밑줄·형광펜은 선택용 체크박스와 구분합니다. 실제 체크 선택의 상태·점수 검증과 낮은 글자 점수 경고는 유지합니다.
- 날짜는 인용 원문에 연·월·일이 명시되고 값이 일치해야 합니다. 시각은 명시된 시계 시각만 해석하며 오전/오후를 추측하거나 상대 시간을 계산하지 않습니다. 입증되지 않은 날짜·시각은 null입니다.
- `오후3시15분~3시30분`은 같은 범위의 오후를 양 끝에 적용합니다. `3시~4시`, 오전·오후 또는 날짜 경계가 불명확한 범위는 확정하지 않습니다. 다른 문장의 오전·오후는 가져오지 않으며 기존 24시간 표기와 OCR 점수 검증은 유지합니다.
- `약·경·쯤·예상`이 붙은 시각은 확정 예약과 구분합니다. 안내로 보존하고, 시각 필드에 남는 경우에도 확인 대상으로 처리합니다. 인용문에서 수식어를 빼도 해당 근거의 시각을 대조합니다.
- 진료 후 안내의 현재 진료일은 예약 날짜와 구분합니다. 현재 진료일로만 만든 진료 일정을 제외하고 검사·다음 예약의 공란 날짜에 복사하지 않습니다. 별도의 예약 근거가 있으면 유지합니다.
- Vision 내부 `basis`·`basis_evidence_ids`는 예약과 선택된 검사의 근거를 구분합니다. 선택된 검사는 날짜 없이도 유지하며, 같은 검사라도 당일·다음 방문 전 등 시행 시점이 다르면 분리합니다. 선택 근거의 상태·점수·위치를 검증하고 불확실한 값은 확인 대상으로 남깁니다. 공개 VisitPlan 형식은 유지합니다.
- 예약의 날짜 필드가 누락되면 `value=null`, `needs_review=true`, `review_reason="incomplete"`를 반환합니다. 가림·잘림·판독 불가 사유가 있으면 보존합니다. 앱도 이전 응답의 누락·잘못된 날짜를 확인 대상으로 표시합니다.
- 준비사항은 인용 원문 전체와 대조합니다. 같은 적용 대상의 안내로 나눈 경우에는 완결된 문장이나 연속 번호 항목이 원문을 빠짐없이 덮어야 합니다. 문장 중간에서 나뉜 항목은 같은 근거·적용 대상이고 본문 전체가 중복·누락 없이 복원될 때 원문 한 항목으로 합칩니다. 서로 다른 구체적 분류나 불확실한 모델 응답은 합치지 않습니다. 조건·부정어·수량과 모든 근거를 보존하고 선택 상태·OCR 점수를 다시 검증합니다.
- 줄 앞 목록 기호 `◆`, `•`, `‣`와 문장 끝 마침표의 생략은 본문 전체가 일치할 때 원문 표기로 복원합니다. 체크박스·선택 기호, 숫자 소수점·범위·본문 구두점은 생략할 수 없습니다.
- 독립 제목(`식이`, `목욕` 등)과 원문에 일치하는 조건 제목(`위내시경 대상자` 등)은 본문에 그대로 복원합니다. 여러 OCR 줄에 걸친 조건도 보존합니다. 제목만으로 안내를 확정하지 않습니다.
- 조건·부정어·수량은 생략할 수 없습니다. 표의 독립 `:selected:` 표시는 별도 체크박스 근거의 선택 상태·점수가 확인된 경우에만 본문 대조에서 제외합니다. 판독 불확실성·부분 실패·유효하지 않은 근거 ID는 계속 확인 필요로 표시합니다.
- 같은 위치의 표 셀과 OCR 줄이 동일한 본문을 제공하면 한 번만 대조하고 근거 ID·원문·좌표는 모두 보존합니다. 셀 안의 선택 토큰은 같은 셀의 선택 근거와 점수가 확인된 경우에만 분리합니다. 미선택·선택 토큰이 섞인 셀은 자동 확정하지 않습니다.
- 여러 줄에 걸친 명칭은 같은 이미지·페이지의 인접한 줄만 이어 대조합니다. 다른 표 행·열, 중간에 빠진 줄, 불명확한 연결은 허용하지 않습니다. 명칭의 소괄호 표시 차이는 허용하되 그 안의 내용은 보존합니다. 날짜·시각에는 이 규칙을 적용하지 않습니다.
- 같은 위치의 줄과 표 셀은 OCR 불확실성도 공유합니다. 중복 근거 중 하나에 점수 정보가 없다고 낮은 글자 점수 경고를 해제하지 않습니다.
- 반복된 금식 양식은 같은 이미지·페이지에서 선택된 상세 문구의 날짜 구분과 시각이 일치할 때만 중복으로 대조합니다. 조건이 추가되거나 선택·글자가 불확실하면 확인 대상으로 남깁니다.
- 표의 `금식`·`금식시간` 머리글은 OCR의 표·열 관계가 확인된 본문에 복원합니다. `진료 후 가실 곳`·`예약된 검사` 제목도 원문대로 유지하며, 제목 처리로 일정 연결 경고를 해제하지 않습니다. 반복된 안내를 여러 근거에서 인용하면 각 근거의 낮은 글자 점수를 확인합니다.
- Vision 내부 응답의 `context_evidence_ids`는 안내의 대상 검사 근거입니다. 전체 `evidence_ids`에 포함돼야 하며, 연결된 일정의 검증된 검사명 전체와 같은 이미지에서 일치해야 본문과 분리합니다. 검사명 필드명·줄바꿈만 허용하고 조건·선택표시·안내 문구를 제외하지 않습니다. 구형 응답은 같은 검증을 통과한 검사명 근거만 식별합니다. 공개 VisitPlan에는 이 내부 필드를 추가하지 않으며 원래 근거는 모두 유지합니다.
- 본문을 온전히 담은 OCR 줄을 우선 인용하고, 배경 글자·다른 선택지가 섞인 큰 표 셀의 중복 인용을 피합니다. 인용된 글자를 잡음으로 간주해 삭제하거나 불확실한 글자를 자동 교정하지 않습니다. 조건·부정어·예외·선택표시와 실제 판독 불확실성 검증은 그대로 적용합니다.
- 같은 줄의 명시된 행정 제목은 본문 전체 대조에서 분리할 수 있습니다. 여러 조건을 `/`로 나눈 응답은 모든 조건이 원문 순서대로 남고 본문 전체가 일치할 때만 허용합니다. 수납·신분증 등 공통 행정 안내와 대상이 필요한 의료 준비사항을 구분합니다.
- 예약(appointment), 접수(check_in), 도착(arrive_by)는 별도 종류를 유지하며 서버 정렬은 예약 시각을 우선합니다.

위 검증은 새로 생성하는 결과에 적용합니다. 이미 저장된 계획의 GET 응답과 기기 캐시를 서버에서 일괄 재작성하지 않습니다.

## 날짜 없는 준비 안내문

`POST /api/plans`는 예약 없이 준비사항만 있는 문서를 `document.doc_type="preparation_guide"`로 반환합니다. 응답 구조와 `schema_version="1.0"`은 유지합니다.

- `events=[]`. 발행일·운영시간·상대 시각으로 일정을 만들지 않습니다.
- 준비사항·조건·문의처·근거는 보존합니다. 준비사항의 `applies_to`와 `timing`은 `null`입니다.
- 준비사항은 `needs_review=true`, `review_reason="unclear_event_link"`로 반환합니다. 판독·근거 오류가 있으면 그 사유를 우선합니다.
- 날짜가 누락되거나 읽히지 않는 예약증은 예약 문서로 유지하고 날짜를 확인 대상으로 남깁니다.
- 같은 병원의 예약증과 준비 안내를 함께 처리하면 `doc_type="mixed"`입니다. 안내를 예약에 자동 연결하지 않습니다. 복수 문서의 병원명 검증 정책은 그대로 적용합니다.

예시: [EX_PREPARATION_GUIDE_001_v1.json](../schema/examples/EX_PREPARATION_GUIDE_001_v1.json). 모든 내용·ID·좌표는 가상 값입니다.

서버 추출과 기존 화면 데이터 변환까지 구현했습니다. 안내 연결·해제 UI, 검사명 자동 채움과 문서별 출처 규격은 후속 통합 대상입니다. 상세 검증 범위는 [TC-FN-010-A](../docs/waterfall/05-테스트/테스트케이스.md)를 참고합니다.

## 생활 안내

퇴원·검사·수술 후 식사·목욕·활동·상처 관리 안내는 `instructions[].category="care"`로 반환합니다. 조건과 원문 근거를 보존하며 `applies_to=null`로 다음 외래 예약과 분리합니다. 생활 안내만 있으면 `doc_type="care_guide"`, `events=[]`입니다. 응답 구조와 버전은 `1.0`을 유지합니다.

선택된 항목의 글자·선택표시 근거를 함께 확인합니다. 미선택·불확실한 표시, 원문 불일치는 확인 대상으로 남깁니다. 연결된 일정이 없다는 이유만으로 생활 안내에 경고를 붙이지 않습니다. 퇴원일·발행일로 일정을 만들거나 새로운 의료 지침을 생성하지 않습니다.

앱은 생활 안내를 ‘일정과 별도로 확인할 안내’에 표시합니다. 예시: [EX_CARE_GUIDE_001_v1.json](../schema/examples/EX_CARE_GUIDE_001_v1.json). 가상 입력이며 실제 환자 자료가 아닙니다. 검증 범위는 [TC-FN-004-D·E](../docs/waterfall/05-테스트/테스트케이스.md)를 참고합니다.

## 반복 호출과 시간 제한

정규화된 동일 이미지 바이트·문서 종류·OCR 설정 조합과 계획의 문서 ID/배포 대상/프롬프트/스키마/검증 정책 조합을 해시합니다. 기존 결과 ID와 legacy `requests/` 경로 인식은 유지합니다. 완료 결과를 먼저 읽어 재사용하므로 claim만 없거나 원본 이미지가 없어도 완료 계획을 다시 분석하지 않습니다.

`uploads`(OCR)와 `results`(계획)에 다음 prefix를 사용합니다.

- `operations/`: version, operation_id, result_id, owner, state, created_at, updated_at, lease_until, expires_at을 기록하는 상태 journal
- `analysis-history/`: AI 호출 직전 남기는 독립적인 불변 intent 기록. 실제 과금 완료를 증명하는 기록은 아닙니다.
- `staged-results/`: 검증을 마친 결과와 만료 시각. 최종 저장 장애 시 AI 재호출 없이 재게시합니다.
- `result-index/`: 결과 ID의 만료 시각과 operation_id. GET과 이미지 로딩에도 같은 만료를 적용합니다.

claim 생성은 create-if-absent, 상태 변경은 ETag/If-Match 조건부 쓰기로 처리합니다. owner와 lease를 확인해 오래된 worker의 신규 호출을 차단합니다. preparing lease는 180초이며, stale preparing 또는 명백한 호출 전 실패만 다시 선점할 수 있습니다. AI 호출 전에 calling과 intent를 기록하며, 호출 후 불확실한 실패는 자동 AI 재시도하지 않습니다. 완료/체크포인트 저장은 동일 내용일 때만 불변 재게시를 허용합니다.

- `preparing`/`calling`: 유효 lease 동안 HTTP 409
- `retryable`: 호출 전 실패. 같은 POST로 안전하게 재시도
- `persisting`: 검증 결과 체크포인트가 있음. 같은 POST로 저장만 재시도
- `completed`: 기존 결과 재사용
- `uncertain`: stale calling, 호출 후 결과 미확보 또는 과거 intent만 남음. HTTP 422, 운영자 확인 필요
- `expired`: 만료 또는 완료 payload와 체크포인트가 모두 없음. HTTP 410, 자동 AI 재호출 없음

인증이 필요한 `GET /api/operations/{operation_id}`로 상태, 결과 ID, 시각, retryable, requires_reconciliation을 확인합니다. 오류 응답의 detail에 operation_id/state/retryable을 제공합니다. status 조회는 AI를 호출하거나 상태를 수정하지 않습니다. persisting의 retryable은 저장 재시도만 의미합니다.

결과·체크포인트·이미지의 논리 만료는 30일입니다(`RESULT_RETENTION_SECONDS`, 앱 `RECOVERY_MAX_AGE_MS`와 같은 값). 이 기간이 지나면 조회 시 410 `analysis_expired`를 반환합니다. 이미 저장된 결과는 저장할 때 정해진 만료 시각을 그대로 따릅니다. 물리 삭제 규칙은 2026-11-30 마지막 수정 후 31일 조건으로 활성화했습니다(아래 검토 기록 참고). 실제 삭제 실행 검증은 아직 하지 않았습니다. operations/analysis-history/result-index는 payload보다 오래 보존해야 하며 컨테이너 전체를 보관 기간 후 삭제하는 규칙을 적용하면 안 됩니다. 구형 결과의 최초 재사용 시 생성 시각을 알 수 없어 논리 만료를 등록 시점부터 계산합니다. 구형 이미지/결과 마이그레이션 정책은 별도 확인이 필요합니다.

신규 `uploads/<document_id>/pNN.jpg`, `uploads/<document_id>/ocr.json`, `uploads/page-checkpoints/<document_id>.json`에는 Blob 인덱스 태그 `retention_class=payload_7d`를 저장합니다. operation journal, intent, 결과·소유권 인덱스, `staged-results/` 체크포인트, legacy 요청 및 `results` 컨테이너에는 이 태그를 적용하지 않습니다. 기존 UUID 경로의 uploads payload 태그 보정은 기본 dry-run인 아래 도구로 대상 확인 후에만 실행합니다. 이 도구는 page-checkpoints를 점검하지 않으며 Blob을 이동하거나 삭제하지 않고 기존 태그를 보존합니다.

```bash
python -m tools.backfill_upload_retention_tags
python -m tools.backfill_upload_retention_tags --apply
```

Azure 수명 주기 규칙 활성화는 별도 운영 작업입니다. 진료 정보가 들어 있어 삭제 대상에 넣어야 하는 경로는 `uploads/<document_id>/`(가림 이미지·OCR 결과), `uploads/page-checkpoints/`(OCR 재시도용 성공 페이지), `uploads/staged-results/`(OCR 저장 복구용 사본), `results/plans/`(일정 결과), `results/staged-results/`(저장 복구용 사본), `results/vision-results/`(문서별 Vision 해석 결과)입니다. `results/`의 경로와 `uploads/staged-results/`에는 보관 태그가 없으므로 경로 기준 규칙이 필요합니다. 태그 기반 규칙은 `uploads/`와 `retention_class == payload_7d`를 함께 필터로 사용하고, 논리 보관 30일을 위해 물리 삭제는 마지막 수정 후 31일 조건으로 정했습니다. 태그 이름의 `7d`는 처음 정한 기간에서 온 이름이며, 기존 Blob 태그와 맞추기 위해 이름은 바꾸지 않습니다.

단순 결과 파일 유실은 만료 전 체크포인트에서 복구됩니다. 개인정보 삭제 요청에는 결과뿐 아니라 체크포인트/이미지도 삭제하고 만료 tombstone을 남기는 별도의 삭제 절차가 필요합니다. 현재 삭제 API/정리 worker는 제공하지 않습니다. 상태 기록, intent, 인덱스, 결과, 체크포인트가 모두 지워지면 과거 호출을 식별할 수 없어 중복 비용을 막을 수 없습니다. 운영자가 uncertain을 풀 때 공급자 처리/과금 내역을 확인하고 결정해야 하며 claim만 삭제해서는 안 됩니다.

Vision 동시성 2개 제한은 프로세스 단위입니다. 여러 인스턴스 전체의 TPM/RPM 제한은 별도 설계가 필요합니다. 요청 전체 Vision 예산은 75초이며 대기 작업은 취소하고 SDK 재시도는 0으로 강제합니다. 타임아웃이 이미 전송한 요청의 과금을 취소하지는 않습니다. 다중 인스턴스 동시성은 ETag CAS/불변 생성 테스트로 검증했으며 실제 Azure 장애·동시성 검증은 수행하지 않았습니다.

Linux 무료 검증 환경은 WSL Ubuntu 26.04의 사용자 영역 uv Python 3.11.18 및 `/home/eunseoyu/.venvs/chaebi311`입니다. 시스템 Python 3.14는 변경하지 않았습니다. `python -B -X utf8 tools/run_offline_checks.py`, `python -m pip check`, `python -B -X utf8 tools/package_api.py --output data/build/hospitalchaebi-api.zip`으로 검증합니다. 오프라인 runner는 서비스 환경변수를 제거하고 외부 DNS/소켓을 차단합니다. 외부 OCR/실제 Vision/Blob 경계만 fixture로 대체하며 원문 검증, Vision 메시지 구성, 결과 저장/조회 코드는 실제 구현입니다. fixture는 합성이므로 실제 Azure 모델 정확도를 입증하지는 않습니다.

### 31일 수명 주기 규칙 검토 기록 (2026-11-30)

적용용 JSON은 [tools/azure/blob-lifecycle-31d.json](../tools/azure/blob-lifecycle-31d.json)에 있습니다. **2026-11-30 사용자 제공 포털 화면에서 새 규칙 두 개의 활성화(사용)를 확인했습니다.** 실제 삭제 실행과 보호 경로 보존 검증은 아직 하지 않았습니다. `enabled: true`인 적용용 파일이며, 기존 정책 전체를 덮어쓰기 전에 다른 규칙이 없는지 확인합니다.

- 사용자 확인: 기존 `delete-after-7days`, `delete-tagged-uploads-after-7days` 비활성화 및 Blob 소프트 삭제 활성화 완료. 소프트 삭제 보존 일수는 미확인입니다.
- 사용자 실행 결과: dry-run `candidates=189 change=0 unchanged=189 failed=0`. UUID 경로의 이미지·OCR 결과만 점검한 결과이며 `--apply`는 실행하지 않았습니다. 연결 문자열 정리는 사용자 수행 예정이며 완료 확인 전입니다.
- `uploads-tagged-payload-31d`: `uploads/`와 `retention_class == payload_7d`를 함께 만족하는 현재 block blob을 마지막 수정 후 31일 초과 시 삭제합니다. `7d` 태그 값은 호환을 위해 유지합니다.
- `untagged-payload-paths-31d`: `uploads/page-checkpoints/`, `uploads/staged-results/`, `results/plans/`, `results/staged-results/`, `results/vision-results/`의 현재 block blob을 같은 조건으로 삭제합니다.
- `save_page_checkpoint()`는 신규 OCR 체크포인트에 보관 태그를 붙입니다. 과거 체크포인트는 이번 dry-run 대상이 아니므로 태그 누락 가능성에 대비해 경로 규칙에도 명시했습니다.
- `operations/`, `analysis-history/`, `result-index/`, `requests/`는 현재 코드에서 보관 태그를 붙이지 않으며 경로 규칙에도 포함하지 않습니다. 향후 코드나 수동 작업으로 이 경로에 보관 태그를 붙이면 안 됩니다.
- 31일 조건·정책 파일을 코드와 대조했습니다. 별도의 팀원 승인 기록은 없습니다. 실제 Azure 파일의 태그·종류 전체 확인, 스냅샷·이전 버전 보관 여부, 적용 후 정리와 복구 기록 보존 확인은 남아 있습니다.
- 규칙 적용일: 2026-11-30 (사용자 제공 포털 화면 기준). 소프트 삭제 보존 중인 데이터까지 31일에 영구 삭제된다는 의미는 아닙니다.

### 기기 토큰 서버 구현 (미배포)

`X-API-Key`와 별도로 `X-Device-Token`을 받습니다. 토큰은 영문 대소문자·숫자·`_`·`-`로 구성된 32~128자이며, 앱은 충분한 난수로 생성하고 보안 저장소에 보관해야 합니다. 서버는 원문을 저장하거나 로그에 쓰지 않고 SHA-256 해시만 내부 소유권 메타데이터에 저장합니다. `server/services/operations.py`의 worker lease `owner`와 기기 소유권은 별개입니다.

- 설정 `REQUIRE_DEVICE_TOKEN` 기본값은 `false`. 꺼진 동안 무토큰 업로드·기존 결과 이용을 유지합니다. 토큰이 있으면 문서 ID 계산에 해시를 추가하여 기기를 분리합니다. 토큰이 없으면 이전 ID 계산을 그대로 사용합니다.
- 소유권은 `uploads` 또는 `results`의 `result-index/device-owners/{ocr|plan}/{result_id}.json`에 최초 생성 후 변경 불가로 저장합니다. 공개 DocumentEvidence·VisitPlan·작업 상태 응답과 Vision 입력에는 토큰·해시를 추가하지 않습니다. 이 메타데이터는 보관 태그를 붙이지 않으며, 수명 주기 삭제 대상에서 제외합니다.
- 토큰이 있는 결과는 설정이 꺼져 있어도 다른 기기·무토큰 요청에 404를 반환합니다. 문서·계획·이미지는 `not_found`, 작업 조회는 기존 계약의 `operation_not_found`를 쓰며 각 경로에서 실제 없음과 동일한 응답으로 숨깁니다. 만료 여부를 응답하기 전에 소유권을 검사합니다.
- `POST /api/plans`는 모든 문서의 소유권을 확인한 뒤 기존 계획 재사용·작업 선점·Vision 호출을 수행합니다. 토큰 요청에 소유권 없는 구형 문서를 섞는 것도 404입니다. 기존 계획 ID·Vision 캐시 키 계산식은 유지하며, 토큰별 문서 ID에서 분리됩니다.
- `REQUIRE_DEVICE_TOKEN=true`이면 `/api/*`의 무토큰 요청은 401, 형식 오류는 설정과 무관하게 400입니다. 소유권 없는 구형 결과는 유효한 토큰을 보내도 404가 됩니다. 이 전환 정책은 운영 확정 전이며 **설정을 켜지 않습니다.** `/health`는 계속 인증 없이 조회합니다.
- 이미지 API: `GET /api/documents/{document_id}/pages/{page}/image` (`page`: 1~10). 문서·소유권·30일 논리 만료를 확인하고 해당 문서에 등록된 JPEG만 반환합니다. 응답은 `Cache-Control: private, no-store`입니다. 앱 원문 사진 화면 연결은 미구현이며 정소윤 담당 작업과 규격을 맞춰야 합니다.
- CORS 허용 헤더에 `X-Device-Token`을 추가했습니다. 앱 연결은 아래 작업본 기준이며 실제 Azure·실기기 검증 및 UI-11 문구 합의는 대기 중입니다.
- 배포 순서: 서버(설정 꺼짐) → 앱 개발 빌드 → 실제 기기 검증 → 구형 결과 정책 합의 → 설정 켜기. 서버 기반 커밋은 `a8b884a`, 앱 연결은 `feature/device-token-app` 미커밋 작업본입니다. 이 기록은 배포 완료를 의미하지 않습니다.

#### 앱 연결 작업본 (2026-11-30, 정책 회신 대기)

- `app/src/api/deviceToken.ts`는 `expo-crypto` 난수 32바이트를 64자리 토큰으로 만들고 `expo-secure-store`에 보관합니다. 복구 기록에는 토큰 대신 별도 난수 식별자만 저장합니다. iOS는 `WHEN_UNLOCKED_THIS_DEVICE_ONLY`, Android는 백업 제외 설정을 사용합니다. iOS 재설치 시 저장값이 유지될 수도 있으므로 재설치를 토큰 삭제로 단정하지 않습니다.
- 공통 요청에 문서 업로드·조회, 일정 생성·조회, 작업 조회와 서버 TTS의 토큰 헤더를 연결했습니다. 저장 완료 전에는 전송하지 않고, 저장 오류 시 무토큰으로 재전송하지 않습니다. 서버 TTS의 저장 오류는 기존 기기 음성 대체 흐름으로 처리합니다. 이미지 화면 연결은 여전히 별도 작업입니다.
- 새 요청은 기기 식별자를 복구 기록에 고정합니다. 앱 재시작 후 토큰이 없어져 다른 식별자가 생겼으면 이전 요청의 전송·폴링을 중단하고 재등록 안내를 표시합니다. 저장 데이터가 손상되면 임의 교체하지 않고 저장 오류로 중단합니다. 토큰·해시는 로그에 쓰지 않습니다.
- 토큰 도입 전 복구 기록은 임시로 무토큰을 유지합니다. 401·404가 오면 재등록 안내 후 중단하며 새 토큰으로 문서를 재귀속시키지 않습니다. `app/src/api/deviceTokenPolicy.ts`의 `allowLegacyRecovery`와 오류 문구를 회신 후 조정합니다. 서버 `REQUIRE_DEVICE_TOKEN=false`는 유지합니다.
- 웹은 개발 모드에서만 `localStorage`를 사용합니다. 운영 웹에서는 보안 저장소 대신 이 방식을 사용하지 않으며 요청을 중단합니다. 모바일 수용 검증을 웹 결과로 대체하지 않습니다.
- 네이티브 의존성 두 개가 추가되어 앱 개발 빌드를 다시 만들어야 합니다. 기존 빌드에 Metro 재시작만으로 적용할 수 없습니다. 코드 테스트 통과와 별도로 같은 기기 재시작·재전송·복구, 다른 기기 조회 거절, 저장 정보 손실, 구형 복구, 이미지 화면과 음성 통신을 실제 기기에서 확인해야 합니다. Azure 설정 변경과 실제 API 호출은 이번 앱 작업에서 수행하지 않았습니다.
- 앱 작업본 검증: `npm run typecheck` 통과, `npm test` 신규 토큰 테스트 10개 포함 총 155개 통과, `npx expo config --type prebuild --json` 성공 및 SecureStore 플러그인 단일 등록 확인. 테스트 로그는 `app/build/device-token-tests.log`(Git 제외)입니다. 실제 네이티브 빌드 성공을 뜻하지 않습니다.
- 2026-11-30 검증: WSL Python 3.11에서 `tools/package_api.py --output data/build/hospitalchaebi-api-device-token.zip` 실행 성공. 새 기기 접근 테스트 12개를 포함한 추출 ZIP의 서버·OCR 등 오프라인 테스트 총 475개 통과, 외부 네트워크 시도 0회, 런타임 파일 35개 포함 확인. 증빙: `data/build/device-token-package.log` (Git 제외). 실제 Azure·앱 수용 검증을 뜻하지 않습니다. Windows Python 3.12 테스트는 호스트의 asyncio 소켓 WinError 10014 때문에 완료하지 못했고 통과로 기록하지 않았습니다.

## 환경변수와 배포 전 합의

### Vision 호출 한도(429) 재시도 대기 — 2026-11-30 미배포 변경

429를 일반 연결 오류와 똑같이 즉시 재시도하면 최대 3회가 수 초 안에 소진될 수 있어, 공급자 대기 시간을 작업 기록에 저장합니다. 이 절은 로컬 구현 상태이며 Azure에 적용한 기록이 아닙니다.

- 공급자 `retry-after-ms`, `x-ms-retry-after-ms`, `Retry-After`(초 또는 HTTP 날짜) 순서로 읽고, 값이 없거나 잘못됐으면 60초를 사용합니다. 저장하는 대기 시간은 올림한 1~86400초이며 공급자 원문 헤더·오류 본문은 로그에 남기지 않습니다.
- 실제 호출에서 429가 발생하면 기존 내부 상태 `retryable`에 `retry_not_before`를 추가합니다. 대기 중 API 응답 상태는 `preparing`, `retryable=false`로 제공하여 기존 앱이 상태 조회를 이어가게 합니다. 실제 AI 호출이 실행 중이라는 뜻은 아닙니다.
- 첫 응답은 503 `service_unavailable`, 실패 문서 코드는 기존 `vision_unavailable`을 유지합니다. `Retry-After` 헤더와 `detail.retry_after_seconds`를 제공합니다. 대기 중 같은 POST는 409 `analysis_in_progress`이며 Vision 재호출·실패 횟수 증가·저장 변경이 없습니다.
- 상태 GET에도 남은 초와 `retry_not_before`를 제공합니다. 상태 조회는 저장 내용을 바꾸거나 AI를 호출하지 않습니다. 대기가 끝나면 기존 `retryable=true`로 돌아가 같은 POST로 이어갈 수 있습니다. 자동 실행 작업이나 서버 내 장시간 sleep은 추가하지 않았습니다.
- SDK 자동 재시도 0, 실제 실패 최대 3회는 유지합니다. 대기 요청 자체는 횟수를 소모하지 않지만 대기 후 실제 호출도 실패하면 횟수가 증가합니다. 이미 `uncertain`인 과거 요청을 자동 해제하지 않습니다.
- 성공한 문서의 해석 캐시는 유지하며 실패 문서만 재호출합니다. 결과·체크포인트가 이미 있으면 AI 호출이 필요 없으므로 대기를 적용하지 않고 기존 결과·저장 복구를 우선합니다. 429 이외 오류와 OCR 재시도 동작은 유지합니다.
- 앱 상태 조회는 기존 90초 예산을 유지합니다. 대기 시간이 길어 조회가 끝나면 사용자가 ‘처리 상태 확인’을 눌러 확인하고, 다시 시도 가능해진 뒤 ‘이어서 처리’를 사용할 수 있습니다. 실제 앱·Azure·429 통합 검증은 별도입니다.
- 자동 검증: `server/tests/test_vision_retry_delay.py` 신규 8개를 포함해 WSL Python 3.11 서버 테스트 432개 통과. 추출 배포 ZIP에서 서버·OCR 등 오프라인 테스트 471개 통과, 외부 호출 0회, 런타임 파일 34개 확인. 증빙: `data/build/vision-retry-delay-checks.log`, `data/build/vision-retry-delay-package.log` (Git 제외). ZIP: `data/build/hospitalchaebi-api-vision-retry-delay.zip`. 실제 Azure·앱 검증은 미실행입니다.

- 기본: API_KEY, CORS_ORIGINS
- 문서: BLOB_CONNECTION_STRING, DI_ENDPOINT, DI_KEY
- 계획: AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_KEY, AZURE_OPENAI_DEPLOYMENT
- 쉬운 설명: AZURE_OPENAI_PLAIN_DEPLOYMENT. Vision 배포와 처리 한도를 나눠 쓰지 않도록 따로 두며, 비어 있으면 503(`plain_not_configured`)을 돌려줍니다.
- 선택: VISION_TIMEOUT_SECONDS, VISION_MAX_COMPLETION_TOKENS, VISION_IMAGE_DETAIL. HTTP 경로는 전체 예산과 무재시도를 우선합니다.

서비스 SDK는 import만으로 Azure를 호출하지 않습니다. 서버는 `.env`를 자동 로드하지 않습니다. 기존 평가 CLI의 `run_layout.py`는 루트 `.env`, `run_vision.py`는 `server/.env`를 읽으며 실제 호출하므로 무료 검증 명령에 포함하지 않습니다.

`candidates`는 PR의 선택적 확장을 보존했으며 schema_version 1.0도 유지했습니다. JSON v1.1을 팀 합의 완료로 선언하지 않습니다. 후보 표시·새 review_reason 문구·앱의 예약/도착 시각 우선순위는 앱 담당과 합의해야 합니다. 문서 간 일정 중복 제거/의미적 충돌 통합은 기존 Vision 구현 범위 밖입니다.

`offline-server-ci.yml`은 PR에서 비밀정보/클라우드 권한 없이 Python 3.11 오프라인 검사만 수행하도록 추가했습니다. 실제 GitHub Actions는 실행하지 않았습니다. 기존 deploy-api.yml은 main push 시 자동 배포하므로 운영 반영은 별도로 결정해야 합니다.


## 이번 작업의 변경 파일 목록

아래는 이전 통합 변경 경로이며, 이번 claim 복구 변경도 모두 미커밋 상태입니다. `data/build/`의 검증 산출물과 로컬 로그는 Git 제외 대상입니다.

- `.github/workflows/deploy-api.yml`
- `server/README.md`
- `server/main.py`
- `server/requirements.txt`
- `server/routers/plans.py`
- `server/schemas/visit_plan.py`
- `server/services/plan_repository.py`
- `.github/workflows/offline-server-ci.yml`
- `eval/README.md`
- `eval/convert_layout.py`
- `eval/fixtures/appointment_sample.custom.synthetic.json`
- `eval/fixtures/appointment_sample.custom.synthetic.ocr-input.json`
- `eval/fixtures/appointment_sample.layout.json`
- `eval/fixtures/appointment_sample.ocr-input.json`
- `eval/fixtures/appointment_sample.png`
- `eval/fixtures/appointment_sample.review.synthetic.layout.json`
- `eval/fixtures/appointment_sample.review.synthetic.ocr-input.json`
- `eval/make_ocr_examples.py`
- `eval/requirements-ocr.txt`
- `eval/run_layout.py`
- `eval/run_vision.py`
- `eval/test_layout_ocr.py`
- `eval/test_ocr_extensions.py`
- `server/__init__.py`
- `server/requirements-ocr.txt`
- `server/routers/documents.py`
- `server/services/__init__.py`
- `server/services/blob.py`
- `server/services/custom_fields.py`
- `server/services/document_analysis.py`
- `server/services/document_intelligence.py`
- `server/services/evidence_validation.py`
- `server/services/layout_ocr.py`
- `server/services/ocr_support.py`
- `server/services/plan_builder.py`
- `server/services/plan_inputs.py`
- `server/services/vision.py`
- `server/tests/fixtures/vision_chat_completion.synthetic.json`
- `server/tests/test_document_analysis.py`
- `server/tests/test_document_intelligence.py`
- `server/tests/test_documents.py`
- `server/tests/test_offline_integration.py`
- `server/tests/test_plans.py`
- `server/tests/test_source_validation.py`
- `tools/package_api.py`
- `tools/run_offline_checks.py`

## claim 복구 작업에서 추가한 파일

- `server/services/operations.py`: ETag journal, intent, checkpoint, retention, 상태 조회
- `server/routers/operations.py`: 인증 상태 조회 API
- `server/tests/storage_fakes.py`: ETag와 원자적 생성 동작을 재현하는 공통 저장소
- `server/tests/test_claim_recovery.py`: 기존 6개 문제와 실패/만료/동시성/보장 한계 회귀 테스트 24개
- `server/tests/test_blob_conditions.py`: 실제 Blob SDK 조건부 요청과 ETag 읽기 테스트 2개

기존 blob/document_analysis/plan_repository, documents/plans 라우터, main, 패키지 목록과 관련 테스트를 함께 조정했습니다. 기존 앱 코드는 변경하지 않았습니다.

## 여러 문서의 같은 예약 합치기

한 요청에 여러 문서를 보내면 `build_plan`이 일정을 정렬하기 전에 `services/event_merge.py`로 서로 다른 문서의 일정을 비교합니다. 같은 문서 안의 일정끼리는 비교하지 않습니다. 날짜가 같다는 이유만으로 합치지 않습니다(FR-011).

| 경우 | 처리 |
| --- | --- |
| 날짜·검사명(둘 다 없으면 진료과)이 같고 같은 종류의 시각이 서로 다르지 않음 | 일정 하나로 합치고 양쪽 근거를 모두 남깁니다. 한쪽에서 못 읽은 시각은 다른 문서 값으로 채웁니다. |
| 위와 같은데 장소·진료과가 서로 다르게 적힘 | 합치되 그 값은 비우고 `conflict`로 두며 양쪽 값을 후보로 남깁니다. |
| 날짜·검사명은 같은데 같은 종류의 시각이 다름 | 합치지 않습니다. 두 일정의 시각을 `conflict`로 두고 양쪽 시각을 후보로 붙입니다. 각 일정의 값은 지우지 않습니다. |
| 날짜·예약 시각·장소·진료과가 같고 검사명만 다름 | 합치지 않습니다. 두 일정의 검사명을 `conflict`로 두고 양쪽 이름을 후보로 붙입니다. 이미 서로 상대 문서의 일정과 합쳐진 일정끼리는 표시하지 않습니다. |
| 날짜가 없거나 다름, 진료와 검사, 한쪽에만 검사명 | 따로 둡니다. 다음 진료(`next_visit`)는 진료로 봅니다. |

합쳐진 일정을 가리키던 준비사항의 `applies_to`는 남은 일정으로 옮기고, 분류·문구(앞 글머리표 제외)·조건·대상 일정이 같은 준비사항은 하나로 남기고 근거를 합칩니다. 다른 문서 값으로 만든 후보는 원문 표기를 알 수 없어 `raw_text=null`, `mark='unknown'`입니다. 이미 등록한 일정과의 비교는 앱의 등록 전 확인 화면이 맡습니다.

## MVP 방법 A: 동일 병원 문서만 통합

복수 document_ids의 병원명은 Vision 값만 보지 않고 원문 근거, 후보 충돌, OCR 검토 상태까지 기존 검증을 통과해야 합니다. 모두 확인된 병원이며 정규화한 이름이 같을 때만 하나의 VisitPlan을 만듭니다. 단일 문서는 병원명이 없더라도 기존 동작을 유지합니다.

정규화는 Unicode NFKC, 대소문자, 공백, 균형 잡힌 소괄호 기호만 처리합니다. 괄호 안의 지점명은 유지하며, 병원/의원 접미사나 법인명·지점명을 제거하거나 별칭을 추측하지 않습니다. 범용 단어인 '병원'만으로는 동일성을 확인하지 않습니다.

- HTTP 422 `hospital_mismatch`: 검증된 병원명들이 서로 다름. 병원별로 나누어 요청해야 합니다.
- HTTP 422 `hospital_unconfirmed`: 누락·불확실한 병원명, 또는 현 정책으로 검증됐다는 기록이 없는 과거 다중 문서 결과. 한 장씩 요청할 수 있습니다.
- 기존 `{error_code, message, detail}` 구조를 유지하며 detail에는 operation_id, state='rejected', retryable=false가 들어갑니다. 오류에 실제 병원명이나 문서 원문은 넣지 않습니다.

거절은 ETag 조건부 쓰기로 claim에 저장하고 동일 요청은 같은 오류로 종료하여 Vision을 다시 부르지 않습니다. OCR·원본·별도 문서 요청은 그대로 보존합니다. 거절 기록 저장 실패 시 호출 결과 불명 상태로 보수적으로 종료하며 자동 재분석하지 않습니다.

새 다중 문서 결과와 체크포인트에는 내부 `result_policy=same-hospital-1` 검증 표식을 기록합니다. 기존 요청 fingerprint는 변경하지 않아 구형 캐시를 우회한 자동 재과금을 피합니다. 검증 표식이 없는 과거 다중 문서 결과/체크포인트는 POST 재사용·복구를 차단합니다. 이미 발행된 과거 결과의 GET과 기기 캐시는 자동 정정하지 않으므로 이전 혼합 계획은 시연에서 제외해야 합니다.

개별 문서 요청이나 문서 구성·순서를 바꾼 요청은 기존 방식에서 다른 계획 요청입니다. 현재 코드는 문서별 Vision 캐시를 사용하므로 동일 문서·근거·모델·프롬프트 등의 캐시가 유효하면 개별 요청에서도 해석을 재사용합니다. 캐시가 없거나 만료됐거나 설정이 달라지면 추가 호출이 생길 수 있습니다. 서버는 거절 후 요청을 자동 분할하거나 재호출하지 않습니다. 모든 기록이 삭제된 경우 과거 호출을 식별할 수 없다는 기존 보장 한계도 유지됩니다.

### 병원명 거절 원인 분석 및 진단 보강 (2026-11-30, 미배포)

**해결한 범위: 로컬 복구 테스트의 합성 응답 병원명 누락. Azure Blob 확인 자료로 병원명 누락에 따른 거절 원인을 재현했고, 새 명시적 병원명 이미지 2장을 기존 배포 서버에 보내 실제 일정 생성 200을 확인했습니다.** 병원 검증·별칭·지점명 정책, API 오류 코드·응답 본문과 기존 거절의 재호출 금지는 바꾸지 않았습니다. 아래 검증은 실제 API 호출 결과이며 Azure 설정은 변경하지 않았습니다.

#### 사용자 Blob 확인으로 추가 확정한 사례

- 사례 A: 병원을 `병원채비`, `status=extracted`, 근거 `E1`로 반환했습니다. 사용자가 제공한 OCR 제목은 `병원채비 · 가상 병원 안내문`이며 이 필드는 현재 원문 검증을 통과합니다. 다만 서비스명을 병원명으로 해석한 의미상 문제가 있습니다.
- 사례 B: 같은 묶음의 다른 문서는 병원 `value=null`, `status=absent`입니다. 사용자가 확인한 이 문서의 OCR 제목도 동일합니다. 이 문서의 병원 누락만으로 현재 다중 문서 정책의 `hospital_unconfirmed`를 재현할 수 있습니다. 모든 문서의 모든 거절 원인을 확인했다는 뜻은 아닙니다.
- 이는 서비스명과 가상 병원이 섞인 테스트 제목에서 모델 결과가 달라진 사례입니다. 복구 자체가 해석 결과를 훼손한 문제로 확인된 것은 아닙니다. 코드는 `병원채비`를 전역 병원 별칭으로 등록하거나 다른 문서의 병원명을 추정해서 채우지 않습니다.

#### 새 테스트 이미지 생성 (Azure 호출 없음)

```powershell
.\.venv\Scripts\python.exe -m tools.make_recovery_samples
```

`data/recovery-samples/recovery-clinic-01.png`, `recovery-clinic-02.png`를 생성합니다. 첫 줄에 `병원명: 가상병원`을 명시하고 서비스명·로고를 넣지 않았습니다. 두 장은 날짜·진료과·장소가 달라 별도 문서로 확인할 수 있습니다. 글꼴이 없으면 `--font`로 한국어 TTF/TTC 경로를 지정합니다. 생성기는 Azure 접속이나 업로드를 하지 않습니다.

기존 `appointment_sample.png`와 저장된 실제 Layout 응답은 과거 재현 자료로 보존합니다. 새 이미지의 실제 OCR은 새로 실행해야 하며 기존 OCR JSON을 새 이미지의 결과인 것처럼 재사용하지 않습니다. PR #32의 `probe_recovery.py`가 반영된 작업본에서는 `--image data/recovery-samples/recovery-clinic-01.png`로 새 샘플을 명시할 수 있습니다. 새 이미지의 실제 OCR·일정 생성 검증은 아래 1회 완료했으며 앱 화면·원문 이미지 조회 검증은 별도입니다. 과거 캐시·거절 기록은 수정하거나 삭제하지 않습니다.

#### 새 샘플의 실제 배포 서버 API 검증 (2026-11-30)

두 이미지를 한 묶음으로 앱에 설정된 HTTPS 배포 서버로 전송했습니다. 이 기록 시점에는 해당 브랜치의 서버 변경을 배포하지 않았습니다. API 키는 로컬 앱 설정에서 읽었으며 결과 기록에 저장하지 않았습니다.

| 단계 | 결과 | 서버 요청 시간 |
| --- | --- | --- |
| `/health` | 200 | 0.47초 (재개 전 확인 0.19초) |
| 첫 이미지 업로드·OCR | 200 succeeded, 제목 `병원명: 가상병원` | 7.91초 |
| 둘째 이미지 업로드·OCR | 200 succeeded, 제목 `병원명: 가상병원` | 6.30초 |
| 두 문서 ID로 일정 생성 | 200, 병원 `가상병원`, 일정 2개 | 성공한 요청 15.18초 |

- 실제 문서·계획·operation ID는 로컬 검증 기록 `data/review/pr41/hospital-diagnostics-original-record.md`와 아래 요청·응답 증빙에 보존하며, README에는 싣지 않습니다(`data/`는 Git 제외).
- 일정: 2026-12-07 09:30 내과·본관 2층 내과 접수, 2026-12-08 09:30 정형외과·본관 3층 정형외과 접수. 날짜는 모두 확인 필요 아님.
- 첫 일정 생성 요청은 로컬 `URLError`로 결과를 받지 못했습니다. 업로드를 반복하지 않고 같은 문서 ID로 재요청해 성공했습니다. 첫 요청의 서버 수신 여부와 정확한 AI 호출 수·과금은 이번 응답만으로 확인하지 않았습니다. 서버의 중복 요청 보호는 그대로 사용했습니다.
- 요청·응답 증빙: `data/live-recovery/20261130T120533Z/`(업로드), `data/live-recovery/20261130T120648Z/`(성공한 일정 생성). 시각은 UTC, 한국시간으로 2026-11-30 21:05~21:07경입니다. Git 제외이며 원본 응답·요약을 로컬에 보관합니다.
- 사용자 후속 확인: Blob에서 두 원문 이미지와 최종 계획 JSON의 두 일정을 확인했습니다. 앱 표시·앱 원문 이미지 조회는 기기 사정으로 미실행이며, Blob 이미지 확인과 구분합니다.
- 사용자 제공 Azure 메트릭: `hospitalchaebi-openai`의 `Azure OpenAI Requests / Sum` 선택 구간에 총 2회, `StatusCode` 분할에서 200 응답 2회가 표시됐습니다. 사용자 설정 시간은 2026-11-30 21:05~21:10 KST입니다. 같은 구간 다른 팀 트래픽의 부재는 미확인이라 이 묶음만의 호출 횟수로 단정하지 않습니다. 캡처에는 시간대·시각은 있으나 절대 날짜는 잘려 있으므로 설정 맥락을 함께 기록합니다.
- 메트릭 증빙 원본 2장과 해석 메모: `data/live-recovery/20261130T120648Z/evidence/azure-openai-requests-total.png`, `azure-openai-requests-status-200.png`, `verification-notes.json`. 복사 전후 SHA-256 일치를 확인했습니다. `data/`는 Git 제외입니다. 과금액·App Service 오류 빈도·백그라운드 완료 로그 집계는 확인하지 않았습니다.
- 이는 새 더미 2장 1묶음의 정상 처리 사례이며 일반적인 정확도·실기기 수용 완료를 의미하지 않습니다. 기존 11/28 거절 기록은 그대로 남아 있습니다.

#### 코드와 로컬 기록에서 확인한 내용

- `data/probe-runs/20261128-024157-timeout.json`의 실제 배포 요청은 02:41:56에 502 `vision_unavailable`과 `retryable`을 기록했습니다. 같은 operation이 `20261128-024355-resume.json`의 02:43:55 요청에서는 422 `hospital_unconfirmed`와 `rejected`를 반환했습니다. 이 기록만으로는 세부 원인을 알 수 없었으나 이후 위 사용자 Blob 확인으로 병원 누락 문서를 확인했습니다. 원본 기록은 Git에서 제외됩니다.
- `data/probe-runs/local-20261128-161642-timeout.json`에는 로컬 2장 요청의 504 calling → retryable → 422가 있습니다. `fix/app-resume-after-calling` 브랜치의 로컬 확인 도구가 사용하는 합성 Vision fixture는 병원을 항상 `absent`로 반환했습니다. 당시 로컬 서버 아카이브 `data/local-recovery/srv.tgz`의 fixture에서도 병원 `status=absent`, 값 없음이 확인됐습니다. 이 상태에서는 복구가 정상이어도 복수 문서 검증이 반드시 실패합니다.
- 합성 fixture의 병원명을 가상 OCR 제목 E1에 실제로 있는 `가상 병원`으로 채웠습니다. `504 → 백그라운드 저장 → 재개 → 200`, Vision 총 2회(재개 시 추가 0회)를 확인하는 회귀 테스트를 추가했습니다. 병원을 누락한 구형 합성 응답이 계속 422가 되는 거절 테스트도 유지합니다. 실제 Azure 모델·프롬프트·원문을 바꾼 것은 아닙니다.
- 코드상 422 원인은 병원 누락, 모델 확인 필요, 인용 근거 불일치·누락, 낮은 OCR 점수·페이지 검토, 일반명·잘못된 괄호 등 병원 식별 불가, 또는 병원 검증 표식 없는 구형 결과입니다. 확인된 병원명이 실제로 다르면 별도 `hospital_mismatch`입니다.
- 부분 실패 뒤에는 성공한 첫 문서의 캐시를 보존하고 실패 문서만 새로 해석합니다. 이후 병원 검증이 실패해도 같은 요청은 기존 거절을 재사용하며, 개별 문서 요청은 유효한 문서 캐시를 재사용합니다. 이미 거절된 요청을 재전송해 자동으로 새 병원명을 얻도록 하지는 않습니다.

#### 새 진단 로그

- `Hospital merge rejected`: 최초 병원 검증 거절. operation ID, 오류 코드, 캐시 재사용 문서의 순번, 문서별 안전한 진단 항목을 기록합니다.
- `diagnostics[].position`: POST의 중복 제거된 문서 목록에서 1부터 시작하는 순번. `reason`: `missing`, `ambiguous`, `insufficient_evidence`, `low_confidence`, `invalid_hospital_name`, `confirmed` 등 고정 코드. `model_status`, `evidence_count`, `invalid_evidence_refs`, `input_review`로 모델 판정과 원문 검증을 구분합니다.
- `Hospital merge blocked unverified stored result`: 구형 결과·체크포인트에 병원 검증 표식이 없어 차단함. 모델이 새로 병원명을 잘못 읽었다는 의미가 아닙니다.
- `Hospital merge rejection reused`: 기존 거절 재사용. `source=hospital_validation`, `unverified_stored_result`, `legacy_unknown`으로 구분합니다. 구형 거절은 원래 원인을 복원할 수 없으므로 `legacy_unknown`입니다.
- 병원명·환자 정보·문서 원문·OCR·후보 값·토큰·해시·자유 형식 모델 오류는 새 로그에 기록하지 않습니다. 응답 본문에도 진단 내용을 추가하지 않습니다.

#### 확인 상태와 남은 검증

1. 사용자가 사례 A/B 묶음의 과거 App Service 로그를 조회했으나 데이터가 없었습니다. 이 확인을 반복할 필요는 없습니다.
2. 사용자가 해당 Blob 작업 기록의 `state=rejected`, `error_code=hospital_unconfirmed`를 확인했습니다. `result_policy`, `rejection_source`는 없었습니다. 추가로 위 두 문서의 Vision 병원 필드와 OCR 제목을 확인해 모델 누락에 따른 거절을 코드로 재현했습니다. 실제 식별자는 로컬 검증 기록에 보존합니다.
3. 새 명시적 병원명 이미지 2장의 실제 OCR·일정 생성 200 확인과 처리 시각·문서 ID 기록은 위와 같습니다. 앱 화면·원문 이미지 조회 및 실제 AI 호출 수·과금 집계는 별도 검증 항목입니다. 다른 사례에서도 명시적 병원명이 누락되면 새 진단 로그·해석 결과로 추가 분석하며, 근거 없는 병원명 추정이나 서로 다른 지점 통합으로 해결하지 않습니다.
4. 진단 변경을 배포한 뒤 새 실패가 발생하면 위 세 로그를 확인합니다. 과거 거절을 지우거나 강제로 재호출하여 진단하지 않습니다. 새 로그는 과거 문서별 원인을 소급해서 만들어 주지 않습니다.

자동 테스트: `server/tests/test_hospital_diagnostics.py` 신규 12개. 2026-11-30 미커밋 작업본에서 WSL Python 3.11로 배포 ZIP을 생성하고 추출 코드의 오프라인 테스트 총 475개 통과, 외부 통신 시도 0회, 런타임 파일 34개 포함을 확인했습니다. 증빙: `data/build/hospital-diagnostics-package.log`, ZIP: `data/build/hospitalchaebi-api-hospital-diagnostics.zip` (Git 제외). 새 이미지의 실제 Azure·실기기 수용 완료를 뜻하지 않습니다.

현재 앱 API 클라이언트는 `error_code`를 보존하고, `app/src/api/planErrors.ts`의 `hospitalMessage()`에서 HTTP 422의 `hospital_mismatch`와 `hospital_unconfirmed`를 구분해 안내합니다. 전자는 병원별로 나누어 보내기, 후자는 안내문을 한 장씩 보내기를 안내합니다. 비어 있지 않은 서버 오류 메시지가 있을 때 적용하며, 그 밖의 422 처리는 기존 공통 흐름을 따릅니다. 이 설명은 현재 코드 기준이며 실제 앱 화면 검증은 팀원 확인 예정입니다.

2026-12-01 PR #41 리뷰 반영 검증: `main` 병합 중 RTM 충돌을 해결한 미커밋 작업본에서 WSL Python 3.11로 `tools/run_offline_checks.py`의 서버·평가 테스트 628개를 모두 통과했습니다. `tools/package_api.py`의 배포 ZIP 검증도 통과했습니다(런타임 파일 35개, 추출 코드 테스트 628개 중 Git 저장소 확인 2개 제외). 두 실행의 외부 통신 시도는 모두 0회입니다. 증빙은 `data/review/pr41/offline-checks-wsl.log`, `package-checks-wsl.log`, `hospitalchaebi-api-pr41.zip`에 보존합니다(Git 제외). Windows Python 3.12 검사는 로컬 소켓 생성 오류로 실패했으며, 이번 통과 결과는 WSL 기준입니다. 실제 Azure 재호출·배포·앱 실기기 검증은 이번에 수행하지 않았습니다.
