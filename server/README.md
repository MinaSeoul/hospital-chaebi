# 병원채비 서버 API

## 구현·배포 상태

문서 업로드·OCR·Vision·원문 검증·예약 통합·부분 실패 복구, 기기별 접근 제어와 음성 API를 제공한다. STT는 서버 API만 구현했으며 앱 녹음·질문 답변은 미연결이다. Custom Neural 실제 학습·호출도 별도 작업이다.

쉬운 설명 생성 API와 앱 전환은 구현되어 있다. 실행에는 `AZURE_OPENAI_PLAIN_DEPLOYMENT` 설정이 필요하며, 생성 실패 시 원문을 유지한다. 실제 배포·호출 기록과 로컬 실기기 검증은 구분한다.

- 배포 SHA·접근 권한 확인: [12/1 통합 후보 기록](../docs/releases/2026-12-01-integration-candidate.md).
- 연결 중단 복구·30일 논리 만료·복원: [12/2 검증 기록](../docs/releases/2026-12-02-recovery-and-evaluation.md).
- 기기 토큰·소유권 검증 실행: [검증 도구 안내](../docs/device-probes.md).
- 앱 검증 범위와 남은 항목: [구현·테스트 인계서](../docs/waterfall/04-구현/구현-테스트-인계서.md).

30일 조회 만료와 Blob 물리 삭제는 별개다. 수명 주기 규칙·소프트 삭제 설정 확인을 실제 자동 삭제 완료로 간주하지 않는다.

저장소 루트에서 실행한다. 배포 환경은 Linux / Python 3.11이다.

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

## 선택표시와 본문 연결

Vision은 이미지에서 선택·목록 기호·강조·불명을 판독합니다. OCR은 글자와 근거 좌표를 제공하며 선택 상태나 표시 점수로 Vision 판독을 덮어쓰지 않습니다.

- 내부 `selections`에 대상 문구·근거 ID·상태·선택 그룹을 기록하고, 필드·시각·안내의 `selection_ids`에서 참조합니다.
- `selection_validation.py`는 같은 이미지의 글자 근거와 대상 일치, 단일 선택 충돌, 미선택·불명 상태를 검사합니다. 실제 이미지가 없는 페이지의 선택은 확정하지 않습니다.
- 날짜와 시각을 함께 둘러싼 강조는 두 필드에서 참조할 수 있습니다. 한 OCR 줄의 선택지는 전체 문구가 선택지 목록임을 확인한 경우에만 분리합니다. 주변 조건·부정어·숫자가 남으면 분리하지 않습니다.
- 판독 점수·날짜·조건·부정어·일정 연결은 별도 검증합니다. 낮은 커스텀 점수만으로 선명한 독립 OCR 근거를 무효화하지 않으며 실제 점수는 응답에 남깁니다.
- 공개 VisitPlan은 유지합니다. 새 추출 규격에는 `selections`가 필수이며, 이 필드가 없는 구형 저장 응답은 기존 검증 경로를 사용합니다. 캐시는 프롬프트·스키마·근거·이미지 해시가 같을 때 재사용합니다. 기존 저장 일정을 자동 변경하지 않습니다.

## 검증 코드

| 구분 | 담당 코드 | 검사 내용 |
| --- | --- | --- |
| 판독 | `reading_validation.py` | OCR 단어 점수, 커스텀 점수, 부분 실패 |
| 해석 | `interpretation_validation.py`, `instruction_validation.py`, `selection_validation.py` | 값·날짜·시각·조건·부정어·이미지 선택 근거 대조 |
| 연결 | `instruction_linking.py` | 일정 참조, 독립 안내, 대상 검사·날짜·조건에 따른 연결 |
| 결과 구성 | `instruction_review.py`, `plan_builder.py` | 검사 순서 적용, 근거 ID 변환, 공개 VisitPlan 구성 |

`build_plan(..., diagnostics=ValidationReport())`로 항목별 내부 진단을 수집할 수 있습니다. `ValidationReport`는 `services/validation_result.py`에 있습니다. `items`에는 문서 ID, 항목 경로, `reading`·`interpretation`·`linking` 원인과 근거 ID를 기록하며 원문·이미지는 넣지 않습니다. 안내 경로는 문장 병합 후 목록의 인덱스입니다.

여러 원인을 함께 보존하며 공개 응답의 `review_reason`은 기존 우선순위를 따릅니다. 자동 일정 연결은 판독·해석 문제가 없는 안내에만 적용하고, 해소한 연결 원인은 `resolved: true`로 기록합니다. 내부 진단은 API 응답에 추가하거나 자동 저장하지 않습니다.

## 근거 이미지 조회

`GET /api/documents/{document_id}/pages/{page}/image`

- 인증: `X-API-Key`와 공통 `deviceRequestHeaders()`의 `X-Device-Token`. 별도 키나 공개 Blob 주소를 만들지 않는다.
- `document_id`와 `page`: 업로드 응답의 문서 ID와 원래 페이지 번호(1~10).
- 응답: 저장된 가림 JPEG 그대로. `Cache-Control: private, no-store`.
- 오류: 인증 실패 401, 문서·사진 없음 또는 다른 기기 소유 404, 보관 기간 만료 410(`analysis_expired`), 페이지 범위 오류 422, 저장소·메타데이터 오류 503. 오류 본문은 기존 공통 형식을 유지한다.
- `check_document_access()`로 소유권을 확인한 뒤 기존 문서·파일 조회 함수로 만료를 검사한다. 다른 기기에는 결과의 존재·만료 여부를 공개하지 않는다. 구형 무토큰 자료는 기존 전환 정책을 따른다.

### 근거에서 사진 찾기

VisitPlan 형식은 변경하지 않는다.

`evidence.page` → 같은 `number`의 `document.pages[]` → `masked_image_id`의 `{document_id}_pNN` → 이미지 API

결과 페이지 번호와 원래 사진 번호는 다를 수 있다. 문서 A의 2쪽 OCR이 실패하고 문서 B와 합쳐진 예:

| 결과의 `evidence.page` | `masked_image_id` | 조회할 사진 |
| --- | --- | --- |
| 1 | `{A}_p01` | A의 1쪽 |
| 2 | `{A}_p03` | A의 3쪽 |
| 3 | `{B}_p01` | B의 1쪽 |

앱의 `resolveEvidenceImage(plan, evidenceId)`가 이 연결을 처리한다. `getDocumentImage(documentId, page, signal)`은 인증 헤더로 한 번 조회하고 HTTP 오류를 구분한 뒤 메모리의 이미지 URI를 반환한다.

```ts
const image = resolveEvidenceImage(plan, evidenceId);
const uri = image
  ? await getDocumentImage(image.sourceDocumentId, image.sourcePage, signal)
  : null;
```

`bbox`는 해당 가림 사진 기준 `[left, top, right, bottom]`의 0~1 좌표다. `evidenceHighlightRect()`는 사진 크기와 표시 영역 크기로 `resizeMode="contain"`의 여백까지 계산한다. 좌표가 없거나 잘못됐으면 사진만 표시하고, 사진 연결 자체가 불명확하면 원문 문장으로 대체한다.

`SourceEvidence`의 **안내문 사진·내용 보기**에서 `EvidencePhotoViewer`를 연다. 같은 사진의 근거를 함께 표시하고 여러 사진은 세로로 배치한다. 확대·이동을 지원한다.

기기에 보관된 유효한 가림 사진을 먼저 읽고, 없거나 손상됐으면 이미지 API로 조회한다. 서버에서 받은 사진은 화면 메모리에서만 사용한다. 권한·누락·만료를 구분해 안내하고 통신 오류에는 사진 재조회만 제공한다. 사진을 열지 못해도 원문 문장은 남긴다.

관련 테스트: `test_document_images.py`, `documentImages.test.ts`, `evidenceImage.test.ts`, `evidencePhotos.test.ts`. 실기기 검증 범위는 [테스트 케이스](../docs/waterfall/05-테스트/테스트케이스.md)에서 관리한다.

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
| `EVENT_RETENTION_ENABLED` | 기본 꺼짐. `true`이면 신규 분석의 일정일 + 30일 보관 정책을 사용. 기존 Azure 31일 삭제 규칙 전환 전에는 켜지 않음. [전환·후속 작업](../docs/event-retention.md) |
| `CORS_ORIGINS` | 선택. Expo 웹을 사용할 때 실제 origin을 쉼표로 구분 |
| `PLAN_EXAMPLE_PATH` | 기본 배포 구조에서는 미설정. 파일 위치를 바꾼 경우에만 절대 경로 지정 |

기본 경로는 Python 파일 위치 기준이므로 실행 디렉터리에 의존하지 않습니다.
예시 JSON은 기존 `schema/examples/` 파일을 그대로 포함합니다. 실행 경로를 `/home/site/wwwroot`로 고정하지 않습니다.
`server/`만 단독 배포하면 예시 JSON이 누락되므로 위 구조를 유지해야 합니다.
배포 패키지에 `.venv/`, `.git/`, 실제 키를 담은 `.env` 파일은 포함하지 않습니다.
`/health`와 기존 예시 GET은 Azure 서비스 설정 없이 동작합니다(예시 조회의 토큰 정책은 위 설명 참고). 실제 문서·계획 API는 아래 환경변수가 필요합니다. Speech 서버 모듈도 현재 배포 패키지에 포함됩니다. TTS/STT 환경 설정·의존성은 [OCR·STT 실행 방법](../eval/README.md)을 참고합니다.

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

## 무료 오프라인 검증

Python 3.11 환경에서 저장소 루트 기준으로 실행합니다. 실제 Azure 자격증명은 필요 없습니다.

```sh
python -m pip install -r requirements.txt -r server/requirements-dev.txt
python -m pip check
python -B tools/run_offline_checks.py
python -B -m unittest tools.test_probe_devices -v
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
- 선택표시는 글자 근거가 아닙니다. 이미지의 Vision 관측을 대상 문구·근거 위치와 연결해 검증합니다.
- OCR의 낮은 단어 점수는 근거 위치와 연결해 해당 항목만 확인 대상으로 둡니다. 부분 실패, 알 수 없는 경고, 위치 연결이 없는 경고는 페이지 전체에 적용합니다.
- 병원명 등이 다른 위치에 선명하게 반복되면 모델이 함께 인용한 근거로 전체 값을 확인합니다. 인용하지 않은 원문이나 지점명 일부만으로 값을 확정하지 않습니다. 모델이 모호하다고 판정한 값도 확인 대상으로 남깁니다.
- 인쇄 시각을 둘러싼 원·밑줄·형광펜은 선택용 체크박스와 구분합니다. 선택 대상·단일 선택 충돌 검증과 낮은 글자 점수 경고는 유지합니다.
- 여러 줄을 함께 강조한 표시는 그 안의 완전한 줄을 각각 인용할 수 있습니다. 실제 선택지는 대상 전체가 일치해야 합니다. `순서·번호` 열로 확인된 숫자는 본문과 구분하되 결과에 보존합니다.
- 날짜는 인용 원문에 연·월·일이 명시되고 값이 일치해야 합니다. 시각은 명시된 시계 시각만 해석하며 오전/오후를 추측하거나 상대 시간을 계산하지 않습니다. 입증되지 않은 날짜·시각은 null입니다.
- `오후3시15분~3시30분`은 같은 범위의 오후를 양 끝에 적용합니다. `3시~4시`, 오전·오후 또는 날짜 경계가 불명확한 범위는 확정하지 않습니다. 다른 문장의 오전·오후는 가져오지 않으며 기존 24시간 표기와 OCR 점수 검증은 유지합니다.
- `약·경·쯤·예상`이 붙은 시각은 확정 예약과 구분합니다. 안내로 보존하고, 시각 필드에 남는 경우에도 확인 대상으로 처리합니다. 인용문에서 수식어를 빼도 해당 근거의 시각을 대조합니다.
- 진료 후 안내의 현재 진료일은 예약 날짜와 구분합니다. 현재 진료일로만 만든 진료 일정을 제외하고 검사·다음 예약의 공란 날짜에 복사하지 않습니다. 별도의 예약 근거가 있으면 유지합니다.
- Vision 내부 `basis`·`basis_evidence_ids`는 예약과 선택된 검사의 근거를 구분합니다. 선택된 검사는 날짜 없이도 유지하며, 같은 검사라도 당일·다음 방문 전 등 시행 시점이 다르면 분리합니다. 선택 관측의 상태·대상·위치를 검증하고 불확실한 값은 확인 대상으로 남깁니다. 공개 VisitPlan 형식은 유지합니다.
- 예약의 날짜 필드가 누락되면 `value=null`, `needs_review=true`, `review_reason="incomplete"`를 반환합니다. 가림·잘림·판독 불가 사유가 있으면 보존합니다. 앱도 이전 응답의 누락·잘못된 날짜를 확인 대상으로 표시합니다.
- 준비사항은 인용 원문 전체와 대조합니다. 같은 적용 대상의 안내로 나눈 경우에는 완결된 문장이나 연속 번호 항목이 원문을 빠짐없이 덮어야 합니다. 문장 중간에서 나뉜 항목은 같은 근거·적용 대상이고 본문 전체가 중복·누락 없이 복원될 때 원문 한 항목으로 합칩니다. 서로 다른 구체적 분류나 불확실한 모델 응답은 합치지 않습니다. 조건·부정어·수량과 모든 근거를 보존하고 선택 상태·OCR 점수를 다시 검증합니다.
- OCR 점수 검사·원문 대조·확대 재판독은 `text_presentation.py`의 공통 기호 규칙을 사용합니다. 줄 앞 꾸밈 기호와 문장 끝 마침표는 위치를 확인해 구분하고, 안내 본문 전체가 일치하면 원문 표기로 복원합니다. 숫자 가림처럼 보이는 `*** 1234`는 제외합니다. 재판독에서도 전체 문구·단어 위치·점수 검증은 유지합니다.
- `주의사항:`처럼 본문 앞에 붙은 제목은 위치를 확인해 제목 글자의 낮은 점수만 제외합니다. 본문에도 같은 글자가 있고 위치가 불명확하면 경고를 유지합니다. 조건과 본문으로 함께 지정된 근거는 조건 제목으로 제거하지 않습니다.
- 화살표·체크 모양의 글머리 기호는 Vision이 해당 근거를 `list_marker`로 판독한 경우에만 줄 앞에서 분리합니다. 실제 선택지, 본문 순서 화살표, 번호, 소수점·범위·시각 구분자와 조건·부정어는 보존합니다. 같은 기호가 본문에도 나오면 OCR 단어 위치를 확인하며, 위치를 모르면 경고를 유지합니다. 손글씨·부분 인식 실패도 기호 규칙으로 해제하지 않습니다.
- 한 줄의 선택지 목록은 선택 대상 전체·순서·그룹이 확인되면 원문과 인용문에 같은 비교 형식을 적용합니다. 대상 사이의 괄호·쉼표 차이만 허용하며, 대상 안의 숫자·조건·부정어, 미선택 항목 추가와 주변 본문 누락은 허용하지 않습니다.
- 독립 제목(`식이`, `목욕` 등)과 원문에 일치하는 조건 제목(`위내시경 대상자` 등)은 본문에 그대로 복원합니다. 여러 OCR 줄에 걸친 조건도 보존합니다. `진료 전`처럼 본문 역할로 명시한 시점 값은 전체 원문이 일치하면 유지하며, 별도 제목을 안내 본문 대신 사용하지 않습니다.
- 조건·부정어·수량은 생략할 수 없습니다. 표의 독립 `:selected:` 표시는 별도 체크박스 근거의 선택 상태·점수가 확인된 경우에만 본문 대조에서 제외합니다. 판독 불확실성·부분 실패·유효하지 않은 근거 ID는 계속 확인 필요로 표시합니다.
- 같은 위치의 표 셀과 OCR 줄이 동일한 본문을 제공하면 한 번만 대조하고 근거 ID·원문·좌표는 모두 보존합니다. 셀 안의 선택 토큰은 같은 셀의 선택 근거와 점수가 확인된 경우에만 분리합니다. 미선택·선택 토큰이 섞인 셀은 자동 확정하지 않습니다.
- 여러 줄에 걸친 명칭은 같은 이미지·페이지의 인접한 줄만 이어 대조합니다. 다른 표 행·열, 중간에 빠진 줄, 불명확한 연결은 허용하지 않습니다. 명칭의 소괄호 표시 차이는 허용하되 그 안의 내용은 보존합니다. 날짜·시각에는 이 규칙을 적용하지 않습니다.
- 장소·위치 열과 검사명·프로그램·추가검사 항목은 머리글·좌표로 확인된 값 블록 전체를 연결합니다. 줄·칸 경계의 쉼표만 구분하고 명칭 안의 숫자·괄호 내용·순서는 보존합니다. 다른 항목·누락된 이어지는 줄·불확실한 머리글은 연결하지 않습니다.
- 같은 위치의 줄과 표 셀은 OCR 불확실성도 공유합니다. 중복 근거 중 하나에 점수 정보가 없다고 낮은 글자 점수 경고를 해제하지 않습니다.
- 반복된 금식 양식은 같은 이미지·페이지에서 선택된 상세 문구의 날짜 구분과 시각이 일치할 때만 중복으로 대조합니다. 조건이 추가되거나 선택·글자가 불확실하면 확인 대상으로 남깁니다.
- 표의 `금식`·`금식시간` 머리글은 OCR의 표·열 관계가 확인된 본문에 복원합니다. `진료 후 가실 곳`·`예약된 검사` 제목도 원문대로 유지하며, 제목 처리로 일정 연결 경고를 해제하지 않습니다. 반복된 안내를 여러 근거에서 인용하면 각 근거의 낮은 글자 점수를 확인합니다.
- Vision 내부 응답은 안내 근거를 `body_evidence_ids`(본문), `condition_evidence_ids`(조건·예외), `context_evidence_ids`(대상 검사·날짜·장소), `selection_evidence_ids`(선택표시)로 나눕니다. 네 목록의 합집합은 전체 `evidence_ids`와 같아야 합니다. 본문에 포함된 조건만 역할 중복을 허용합니다. 조건은 인용한 원문과 대조하고 본문에도 보존합니다.
- 대상 근거는 연결된 일정의 값 전체와 같은 이미지에서 일치해야 본문과 분리합니다. 날짜·시각 문맥은 같은 일정·근거에서 검증된 날짜·시각·범위·요일만 인정합니다. `검사 4시간 전`, `약 10시`, 조건·다른 시각이 섞인 줄은 문맥으로 제외하지 않습니다.
- 검사명에 판독 점수 경고만 있고 인용·선택·값 대조를 통과했다면, 명시적 본문과 구분된 동일 검사명은 대상 문맥으로 사용합니다. 검사명의 판독 경고는 유지하고 본문에는 본문 자체의 검증 결과를 적용합니다. 날짜·시각·장소의 불확실성에는 이 규칙을 적용하지 않습니다.
- 조건 없는 `<검사명> 안내문` 제목도 대상 근거로 인정합니다. 조건·안내 문구를 대상으로 분류해 제외하지 않습니다. 선택은 이미지 판독 결과와 글자 근거로 검증하며 OCR 표시 ID는 필수가 아닙니다. 공개 VisitPlan에는 역할 필드를 추가하지 않으며 원문·좌표·근거 ID를 유지합니다. 역할 목록이 없는 구형 응답은 기존 검증 경로를 사용합니다.
- 모델에 전달하는 본문 줄·표 셀은 길이로 자르지 않습니다. 긴 문단 끝의 조건·예외까지 전달하며, 변경된 추출 규격은 새 Vision 호출에 적용합니다. OCR 점수 기준은 유지하고, 해석 이후 낮은 점수의 인용 줄은 아래 이미지 재판독으로 확인할 수 있습니다.
- 본문을 온전히 담은 OCR 줄을 우선 인용하고, 배경 글자·다른 선택지가 섞인 큰 표 셀의 중복 인용을 피합니다. 인용된 글자를 잡음으로 간주해 삭제하거나 불확실한 글자를 자동 교정하지 않습니다. 조건·부정어·예외·선택표시와 실제 판독 불확실성 검증은 그대로 적용합니다.
- 같은 줄의 명시된 행정 제목은 본문 전체 대조에서 분리할 수 있습니다. 여러 조건을 `/`로 나눈 응답은 모든 조건이 원문 순서대로 남고 본문 전체가 일치할 때만 허용합니다. 수납·신분증 등 공통 행정 안내와 대상이 필요한 의료 준비사항을 구분합니다.
- 예약(appointment), 접수(check_in), 도착(arrive_by)는 별도 종류를 유지하며 서버 정렬은 예약 시각을 우선합니다.

위 검증은 새로 생성하는 결과에 적용합니다. 이미 저장된 계획의 GET 응답과 기기 캐시를 서버에서 일괄 재작성하지 않습니다.

## 날짜 없는 준비 안내문

### 일정과 안내의 구분

- 실제 예약·시행이 명시된 검사 항목은 시각이 없어도 `events[]`에 각각 남긴다. 날짜가 없으면 날짜만 확인 대상으로 남기며, 현재 진료일·운영시간으로 채우지 않는다.
- 일반 검사 설명·운영시간·명확한 미선택 옵션은 예약 일정으로 추출하지 않는다. 날짜 없는 일반 준비 안내는 `instructions[]`에 보존하고 기존 일정 연결 대상으로 사용한다. 선택이 모호하거나 추출과 선택 판독이 충돌하면 확인 상태를 유지한다.
- 같은 날·장소의 CBC·LDL 등도 각 `event_id`·근거·준비사항 연결을 보존한다. 앱의 채혈 묶음은 목록 표시만 바꾸며 API·저장 형식은 그대로다. 시각·장소·회차·출처가 다르거나 불확실하면 묶지 않는다.
- 평가의 추출 단위는 개별 진료·검사 항목이다. 화면 카드 수와 분리해 집계하며, 정답 시트에도 같은 기준을 적용한다. 미검수 정답을 모델 출력에 맞춰 바꾸지 않는다.

`POST /api/plans`는 예약 없이 준비사항만 있는 문서를 `document.doc_type="preparation_guide"`로 반환합니다. 응답 구조와 `schema_version="1.0"`은 유지합니다.

- `events=[]`. 발행일·운영시간·상대 시각으로 일정을 만들지 않습니다.
- 준비사항·조건·문의처·근거는 보존합니다. 준비사항의 `applies_to`와 `timing`은 `null`입니다.
- 준비사항은 `needs_review=true`, `review_reason="unclear_event_link"`로 반환합니다. 판독·근거 오류가 있으면 그 사유를 우선합니다.
- 날짜가 누락되거나 읽히지 않는 예약증은 예약 문서로 유지하고 날짜를 확인 대상으로 남깁니다.
- 같은 병원의 예약증과 준비 안내를 함께 처리하면 `doc_type="mixed"`입니다. 검증된 대상 검사와 조건으로 일정이 하나로 특정되는 안내만 자동 연결합니다. 구체적인 기준은 아래 준비 안내 연결 절을 참고합니다.

예시: [EX_PREPARATION_GUIDE_001_v1.json](../schema/examples/EX_PREPARATION_GUIDE_001_v1.json). 모든 내용·ID·좌표는 가상 값입니다.

안내 연결·해제 UI와 원문 사진 조회를 지원합니다. 상세 검증 범위는 [TC-FN-010-A](../docs/waterfall/05-테스트/테스트케이스.md)를 참고합니다.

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

오프라인 검증 명령은 `python tools/run_offline_checks.py`, `python -m pip check`, `python tools/package_api.py --output data/build/hospitalchaebi-api.zip`이다. 실행기는 서비스 환경변수와 외부 DNS·소켓을 차단하고 OCR·Vision·Blob 경계만 합성 데이터로 대체한다. 실제 모델 정확도는 별도 데이터로 평가한다.

### 31일 수명 주기 규칙 검토 기록 (2026-11-30)

2026-12-05 후속: 사용자가 두 규칙을 ‘사용 안 함’으로 바꿨다고 알렸습니다. 정책 JSON도 현재는 `enabled: false`입니다. 아래는 당시 적용 이력입니다. 별도 `hospitalchaebi-retention` Function 배포·Timer 등록과 실제 저장소 dry-run(1072개 검사, 후보 31개, 삭제 0개)을 확인했습니다. 매일 한국 시각 03:00, 실제 삭제 꺼짐입니다. 이번 API 코드의 main 배포와 정책 활성화는 아직 별도입니다. [현재 설정·비용 확인 범위](../docs/retention-function-setup.md)를 따릅니다.

정책 JSON은 [tools/azure/blob-lifecycle-31d.json](../tools/azure/blob-lifecycle-31d.json)에 있습니다. **2026-11-30 사용자 제공 포털 화면에서 새 규칙 두 개의 활성화(사용)를 확인했습니다.** 실제 삭제 실행과 보호 경로 보존 검증은 아직 하지 않았습니다. 당시에는 `enabled: true`로 적용했으며, 현재 파일은 위 후속 기록의 비활성 상태입니다. 기존 정책 전체를 덮어쓰면 다른 규칙이 소실될 수 있습니다.

- 사용자 확인: 기존 `delete-after-7days`, `delete-tagged-uploads-after-7days` 비활성화 및 Blob 소프트 삭제 활성화 완료. 소프트 삭제 보존 일수는 미확인입니다.
- 사용자 실행 결과: dry-run `candidates=189 change=0 unchanged=189 failed=0`. UUID 경로의 이미지·OCR 결과만 점검한 결과이며 `--apply`는 실행하지 않았습니다. 연결 문자열 정리는 사용자 수행 예정이며 완료 확인 전입니다.
- `uploads-tagged-payload-31d`: `uploads/`와 `retention_class == payload_7d`를 함께 만족하는 현재 block blob을 마지막 수정 후 31일 초과 시 삭제합니다. `7d` 태그 값은 호환을 위해 유지합니다.
- `untagged-payload-paths-31d`: `uploads/page-checkpoints/`, `uploads/staged-results/`, `results/plans/`, `results/staged-results/`, `results/vision-results/`의 현재 block blob을 같은 조건으로 삭제합니다.
- `save_page_checkpoint()`는 신규 OCR 체크포인트에 보관 태그를 붙입니다. 과거 체크포인트는 이번 dry-run 대상이 아니므로 태그 누락 가능성에 대비해 경로 규칙에도 명시했습니다.
- `operations/`, `analysis-history/`, `result-index/`, `requests/`는 현재 코드에서 보관 태그를 붙이지 않으며 경로 규칙에도 포함하지 않습니다. 향후 코드나 수동 작업으로 이 경로에 보관 태그를 붙이면 안 됩니다.
- 31일 조건·정책 파일을 코드와 대조했습니다. 별도의 팀원 승인 기록은 없습니다. 실제 Azure 파일의 태그·종류 전체 확인, 스냅샷·이전 버전 보관 여부, 적용 후 정리와 복구 기록 보존 확인은 남아 있습니다.
- 규칙 적용일: 2026-11-30 (사용자 제공 포털 화면 기준). 소프트 삭제 보존 중인 데이터까지 31일에 영구 삭제된다는 의미는 아닙니다.

### 기기 토큰과 소유권

`X-API-Key`와 별도로 `X-Device-Token`을 받습니다. 토큰은 영문 대소문자·숫자·`_`·`-`로 구성된 32~128자이며, 앱은 충분한 난수로 생성하고 보안 저장소에 보관해야 합니다. 서버는 원문을 저장하거나 로그에 쓰지 않고 SHA-256 해시만 내부 소유권 메타데이터에 저장합니다. `server/services/operations.py`의 worker lease `owner`와 기기 소유권은 별개입니다.

- 설정 `REQUIRE_DEVICE_TOKEN` 기본값은 `false`. 꺼진 동안 무토큰 업로드·기존 결과 이용을 유지합니다. 토큰이 있으면 문서 ID 계산에 해시를 추가하여 기기를 분리합니다. 토큰이 없으면 이전 ID 계산을 그대로 사용합니다.
- 소유권은 `uploads` 또는 `results`의 `result-index/device-owners/{ocr|plan}/{result_id}.json`에 최초 생성 후 변경 불가로 저장합니다. 공개 DocumentEvidence·VisitPlan·작업 상태 응답과 Vision 입력에는 토큰·해시를 추가하지 않습니다. 이 메타데이터는 보관 태그를 붙이지 않으며, 수명 주기 삭제 대상에서 제외합니다.
- 토큰이 있는 결과는 설정이 꺼져 있어도 다른 기기·무토큰 요청에 404를 반환합니다. 문서·계획·이미지는 `not_found`, 작업 조회는 기존 계약의 `operation_not_found`를 쓰며 각 경로에서 실제 없음과 동일한 응답으로 숨깁니다. 만료 여부를 응답하기 전에 소유권을 검사합니다.
- `POST /api/plans`는 모든 문서의 소유권을 확인한 뒤 기존 계획 재사용·작업 선점·Vision 호출을 수행합니다. 토큰 요청에 소유권 없는 구형 문서를 섞는 것도 404입니다. 기존 계획 ID·Vision 캐시 키 계산식은 유지하며, 토큰별 문서 ID에서 분리됩니다.
- `REQUIRE_DEVICE_TOKEN=true`이면 `/api/*`의 무토큰 요청은 401, 형식 오류는 설정과 무관하게 400입니다. 소유권 없는 구형 결과는 유효한 토큰을 보내도 404가 됩니다. 12/1 배포 서버의 필수 설정 적용·접근 검증 기록은 [통합 후보 기록](../docs/releases/2026-12-01-integration-candidate.md)을 따릅니다. 코드 기본값 false와 배포 설정을 구분합니다. `/health`는 계속 인증 없이 조회합니다.
- 이미지 API는 소유권·30일 논리 만료를 확인하고 해당 문서에 등록된 JPEG만 반환합니다. 앱의 로컬 사진 우선 조회와 서버 대체 조회는 위 ‘근거 이미지 조회’를 따릅니다.
- CORS 허용 헤더에 `X-Device-Token`을 포함합니다. 준비 안내 비교 API도 계획의 소유권과 만료를 확인한 뒤 실행합니다.
- 적용 순서: 서버(설정 꺼짐) → 앱 개발 빌드 → 실제 기기 검증 → 구형 결과 정책 합의 → 설정 켜기. 통합 코드 검증과 운영 설정 변경은 별개입니다.

#### 앱 연결

- `app/src/api/deviceToken.ts`는 `expo-crypto` 난수 32바이트를 64자리 토큰으로 만들고 `expo-secure-store`에 보관합니다. 복구 기록에는 토큰 대신 별도 난수 식별자만 저장합니다. iOS는 `WHEN_UNLOCKED_THIS_DEVICE_ONLY`, Android는 백업 제외 설정을 사용합니다. iOS 재설치 시 저장값이 유지될 수도 있으므로 재설치를 토큰 삭제로 단정하지 않습니다.
- 문서 업로드·조회, 일정 생성·조회, 준비 안내 비교, 작업 조회, 원문 이미지와 서버 TTS 요청은 공통 기기 헤더를 사용합니다. 토큰 저장 완료 전에는 전송하지 않고, 저장 오류 시 무토큰으로 재전송하지 않습니다. 서버 TTS의 저장 오류는 기존 기기 음성 대체 흐름으로 처리합니다.
- 새 요청은 기기 식별자를 복구 기록에 고정합니다. 앱 재시작 후 토큰이 없어져 다른 식별자가 생겼으면 이전 요청의 전송·폴링을 중단하고 재등록 안내를 표시합니다. 저장 데이터가 손상되면 임의 교체하지 않고 저장 오류로 중단합니다. 토큰·해시는 로그에 쓰지 않습니다.
- 토큰 도입 전 복구 기록은 `app/src/api/deviceTokenPolicy.ts`의 `allowLegacyRecovery`에 따라 무토큰으로 시도합니다. 필수 설정 서버에서 401·404가 오면 재등록 안내 후 중단하며 새 토큰으로 문서를 재귀속시키지 않습니다. 이 앱 설정은 서버의 토큰 필수 설정을 해제하지 않습니다.
- 웹은 개발 모드에서만 `localStorage`를 사용합니다. 운영 웹에서는 보안 저장소 대신 이 방식을 사용하지 않으며 요청을 중단합니다. 모바일 수용 검증을 웹 결과로 대체하지 않습니다.
- 네이티브 의존성 두 개가 추가되어 앱 개발 빌드를 다시 만들어야 합니다. 기존 빌드에 Metro 재시작만으로 적용할 수 없습니다. 코드 테스트 통과와 별도로 같은 기기 재시작·재전송·복구, 다른 기기 조회 거절, 저장 정보 손실, 구형 복구, 이미지 화면과 음성 통신을 실제 기기에서 확인해야 합니다. Azure 설정 변경과 실제 API 호출은 이번 앱 작업에서 수행하지 않았습니다.
- 자동 검사와 실기기 수용 검증 기록은 [TC-NF-004](../docs/waterfall/05-테스트/테스트케이스.md)에서 관리합니다.

## 환경변수와 배포 전 합의

### Vision 호출 한도(429) 재시도 대기

429 응답의 재시도 대기 시간을 작업 기록에 저장합니다. 배포·실기기 검증 상태는 [TC-FN-003-R](../docs/waterfall/05-테스트/테스트케이스.md)을 참고합니다.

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

응답의 `schema_version`은 `1.0`이며 불확실한 값은 `candidates`에 보존합니다. 문서 간 예약 중복·시각 충돌은 `event_merge.py`에서 처리합니다. 전체 응답 규격은 [API 설계서](../docs/waterfall/02-시스템설계/API설계서.md)를 참고합니다.

`offline-server-ci.yml`은 PR에서 비밀정보·클라우드 권한 없이 Python 3.11 오프라인 검사를 수행합니다. `deploy-api.yml`은 main push 시 자동 배포합니다.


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

개별 문서 요청이나 문서 구성·순서를 바꾼 요청은 별도 요청입니다. 문서별 Vision 결과는 캐시 키와 만료 조건이 일치할 때 재사용합니다. 캐시가 없거나 입력·설정이 바뀌면 추가 호출이 발생할 수 있습니다. 서버는 거절 후 요청을 자동 분할하거나 재호출하지 않습니다. 모든 기록이 삭제된 경우 과거 호출을 식별할 수 없다는 기존 보장 한계도 유지됩니다.

앱은 `hospital_mismatch`와 `hospital_unconfirmed`를 구분해 병원별 전송 또는 한 장씩 전송을 안내합니다.

## 낮은 OCR 점수 재확인

- 기본 OCR 뒤 낮은 점수의 인쇄체 구간을 `prebuilt-read`로 다시 읽는다. 가까운 같은 열의 줄은 묶고, 떨어진 구간과 긴 문단은 나눈다. 손글씨·위치 불명·부분 실패 구간은 제외한다.
- 문서 요청당 최대 4회, 동시 2회, 호출당 10초, 추가 단계 전체 20초다. 기본 OCR을 포함한 60초 제한 안에서 수행하며 Read의 HTTP 재시도는 하지 않는다. 시간 초과가 이미 보낸 요청의 과금을 취소하지는 않는다.
- 원문과 단어 위치가 일치하고 점수가 0.8 이상인 단어만 판독 경고를 해소한다. 원래 글자·좌표·점수는 유지한다. 글자·숫자·부정어가 달라지거나 재판독에 실패하면 경고를 유지한다.
- 재판독에서 줄이 나뉘면 좌표로 같은 행을 모아 전체 문구를 대조한다. 항목명 뒤 콜론 차이는 허용하지만 시각의 숫자 사이 콜론은 유지한다. 손글씨·다른 행·문구 변경은 통과시키지 않는다.
- 단어별 결과는 `quality.low_confidence_words[].recheck`, 페이지별 실행·보류 통계는 `quality.recheck_summary`에 기록한다. 저장된 OCR을 재사용할 때는 재호출하지 않는다.

### 이미지 재판독

- Vision 해석 뒤에도 낮은 OCR 점수가 남은 인용 줄은 가림 사진에서 잘라 같은 Azure OpenAI 배포에 별도로 전사 요청한다. OCR 답안·추출 값은 전달하지 않는다.
- 문서당 최대 8줄을 한 요청으로 처리한다. 추가 호출은 최대 12초이며 전체 Vision 요청 예산 안에서만 실행한다. 남은 시간이 2초 미만이면 생략하고 재시도하지 않는다.
- 인쇄체 줄 전체를 명확하게 읽었고 OCR과 일치할 때만 해당 줄의 점수 경고를 해소한다. 숫자·조건·부정어가 달라지면 글자를 자동 교정하거나 경고를 지우지 않는다. 손글씨·부분 실패·모델의 모호함·충돌·일정 연결 문제는 유지한다.
- 원문·좌표·기존 OCR 점수는 보존한다. `reading_confirmation`은 내부 근거의 별도 확인 기록이며 실제 confidence 점수를 만들지 않는다. 표 셀은 같은 사진·영역의 전체 문구가 같은 경우에만 기록을 공유한다.
- 사용량은 Vision 총 사용량에 합산한다. `reading_check`에 시도·확인 줄 수와 추가 호출 사용량을 기록한다. 확인 결과는 이미지·원문·판독 규격을 포함한 기존 Vision 캐시에 저장한다. 공개 VisitPlan 규격과 화면 흐름은 바뀌지 않는다.

## 준비 안내 연결

- 같은 분석 요청에서 검증된 검사명·제목·구역으로 대상을 찾고, 명시된 검사일·오전/오후 조건으로 후보를 좁힌다. 같은 검사의 복수 예약도 일정 하나로 특정되면 연결한다. 다른 병원, 남은 복수 후보, 불명확한 대상·선택표시, 생활 안내는 자동 연결하지 않는다. 기존 명시적 복수 연결은 유지한다.
- 오전·오후 조건은 확인된 예약 시각과 대조한다. 상대 준비 시점, 조건·예외·부정어와 근거는 그대로 보존한다. 일정 연결로 판독·해석 경고를 해제하지 않는다.
- 환자 상태에 관한 조건은 본문에 남긴다. 조건에 해당하는지 추정하지 않으며, 그 조건만으로 명확한 대상 검사와의 연결을 막지 않는다. 본문의 읽기·인용 경고와 대상 연결은 별도로 판정한다.
- 예약이 없는 준비 안내도 같은 구역의 대상 제목을 인용할 수 있다. 제목은 안내 본문 앞에 보존하며, 다른 구역·페이지나 조건 문장을 제목으로 제외하지 않는다.
- 선택표시는 검증된 Vision 관측을 사용한다. 불명확·미선택·충돌 관측은 연결을 막으며, 관측 형식이 없는 구형 응답에는 기존 OCR 표시 검사를 적용한다.
- 장소를 나눠 인용하면 같은 이미지의 고유한 층 안내와 해당 예약 줄의 장소인지 확인한다. 안내의 대상 근거에는 검증된 검사명과 장소가 함께 적힌 줄도 사용할 수 있다. 본문·조건·부정어를 대상 근거로 제외할 수 없다.
- Vision이 목록 기호로 확인한 문장 앞 장식은 낮은 OCR 점수만으로 본문 경고를 만들지 않는다. 본문 글자·숫자·손글씨·불명확한 표시는 기존 기준을 유지한다.
- 표시와 본문이 같은 OCR 줄에 있으면, 검증된 Vision 관측이 있는 경우에만 인용 역할을 공유할 수 있다. 해당 줄은 본문·조건 대조에 그대로 포함한다.
- 예약이 없고 명확한 검사·시술·수술·퇴원 후 안내만 있으면 `care_guide`로 분류하며 예약 연결을 요구하지 않는다.
개별 문서 요청이나 문서 구성·순서를 바꾼 요청은 기존 방식에서 다른 계획 요청입니다. 현재 코드는 문서별 Vision 캐시를 사용하므로 동일 문서·근거·모델·프롬프트 등의 캐시가 유효하면 개별 요청에서도 해석을 재사용합니다. 캐시가 없거나 만료됐거나 설정이 달라지면 추가 호출이 생길 수 있습니다. 서버는 거절 후 요청을 자동 분할하거나 재호출하지 않습니다. 모든 기록이 삭제된 경우 과거 호출을 식별할 수 없다는 기존 보장 한계도 유지됩니다.

## 병원명 거절 진단

병원명 누락, 불확실한 판독, 근거 불일치 또는 구형 결과의 검증 표식 누락은 `hospital_unconfirmed`로 거절합니다. 확인된 병원이 서로 다르면 `hospital_mismatch`입니다. 병원명을 다른 문서에서 추정하거나 서로 다른 지점을 합치지 않습니다.

| 로그 | 의미 |
| --- | --- |
| `Hospital merge rejected` | 최초 검증 거절. 문서 순번과 고정된 진단 코드를 기록 |
| `Hospital merge blocked unverified stored result` | 구형 결과·체크포인트에 병원 검증 표식 없음 |
| `Hospital merge rejection reused` | 기존 거절 재사용. 원인이 보존되지 않은 구형 기록은 `legacy_unknown` |

`diagnostics[].position`은 중복 제거한 요청 문서의 1부터 시작하는 순번입니다. `reason`, `model_status`, `evidence_count`, `invalid_evidence_refs`, `input_review`로 모델 판정과 원문 검증을 구분합니다. 원문·병원명·후보 값·토큰·해시·공급자 오류 본문은 로그에 남기지 않습니다.

성공한 문서의 해석 캐시는 유지합니다. 병원 검증으로 거절된 동일 요청은 기존 거절을 반환하며, 재전송만으로 모델을 다시 호출하지 않습니다. 진단 로그는 과거 문서별 원인을 소급 복원하지 않습니다.

앱은 `planErrors.ts`에서 `hospital_mismatch`에는 병원별로 나누어 보내기, `hospital_unconfirmed`에는 안내문을 한 장씩 보내기를 안내합니다.

재현용 이미지 생성:

```powershell
.\.venv\Scripts\python.exe -m tools.make_recovery_samples
```

`data/recovery-samples/recovery-clinic-01.png`, `recovery-clinic-02.png`를 생성합니다. 병원명은 `가상병원`이며 두 문서의 날짜·진료과·장소가 다릅니다. 한국어 글꼴이 없으면 `--font`로 TTF/TTC 파일을 지정합니다. 생성 과정은 Azure를 호출하지 않습니다.

검증 기록은 [TC-FN-003-HOSP](../docs/waterfall/05-테스트/테스트케이스.md)와 [RTM](../docs/waterfall/01-요구사항분석/요구사항추적매트릭스-RTM.md)에 있습니다. 2026-11-30 새 더미 2장의 실제 OCR·일정 생성은 성공했고, 앱 화면·이미지 조회 수용 검증은 별도입니다. 원본 응답·메트릭·재현 기록은 `data/review/pr41/`, `data/live-recovery/`에 보존합니다(Git 제외).

## 저장 일정과 준비 안내 비교

`POST /api/plans/{plan_id}/links`는 저장된 분석 결과의 미연결 안내를 새 일정·기기 일정과 비교한다. 기존 계획 생성 API의 복구·저장 흐름은 변경하지 않는다.

- 요청: `today`(YYYY-MM-DD), `candidates`(최대 200개), `excluded_keys`(선택 제외·합친 일정).
- 후보: `key`, `title`, `hospital`, `exam_name`, `date`, `time`, `confirmed`, `revision`. 앱은 사용자 수정값을 반영하며 불확실한 시각은 null로 보낸다.
- 응답: `plan_id`, `fingerprint`, `decisions[]`, `usage`. 안내별 `status`는 `automatic` / `confirm` / `unresolved` / `unchanged`다. 자동 연결은 `targets: [{key, revision}]`와 근거 ID를 반환한다. 단일 대상일 때만 기존 `target_key`·`target_revision`도 채운다. `unchanged`는 원래 연결을 유지한다.
- AI는 같은 병원의 예정·날짜 미정 후보를 모두 비교한다. 확인된 다른 병원·과거 일정·선택 제외 일정은 제외한다. 후보 40개, 안내 40개, 비교쌍 240개, 입력 70,000자를 넘으면 자동 연결을 보류한다. 상위 일부만 비교한 뒤 유일한 후보라고 판단하지 않는다.
- 원문 대상 구절·날짜 근거·후보 ID를 검증한다. 반복 예약, 병원 미정, 검사 부위·조영·진정 여부 차이, 명시적 날짜·오전/오후 조건은 자동 확정을 제한한다. 기존 안내 본문·조건·판독 경고는 수정하지 않는다.
- 같은 Azure OpenAI 설정을 사용한다. 이미지 재전송 없이 텍스트를 한 번 비교한다. 요청당 35초, 프로세스당 동시 2회, SDK 내부 자동 재시도 없음. 동일 입력은 프로세스 메모리에서 성공 결과를 10분, 실패를 완료 시점부터 30초간 재사용한다. 진행 중 요청은 함께 기다린다. 워커 간·재시작 이후의 과금 중복 방지는 보장하지 않는다.
- 인증·기기 소유권·분석 결과 만료는 기존 계획 조회를 따른다. 권한과 만료를 확인한 뒤 비교 캐시를 조회하거나 AI를 호출한다. 만료·누락은 410·404, 비교 실패는 503이다. 연결 자체는 기기에 저장한다. API가 실패해도 기존 결과 조회와 수동 연결은 가능하다.
- 앱은 결과/연결 화면에서 자동 비교한다. 일시적인 통신 실패는 화면에 머무르거나 앱에 돌아왔을 때 30초 간격으로 최대 3회 시도하고, 이후 수동 재시도를 제공한다. 저장 일정 조회가 실패하면 후보를 빼고 비교하지 않는다. 401·403·404·410·422는 자동 재시도하지 않는다. 저장 일정의 관련 값이 바뀌면 이전 자동 연결을 사용하지 않고 다시 비교한다. 사용자 연결·연결 해제는 덮어쓰지 않는다. 이 API는 예약을 새로 만들거나 기존 예약을 병합하지 않는다.

공통 준비 안내:

- 같은 문서의 공통 안내는 `document.pages[].masked_image_id`에서 확인한 원문 출처와 일정 근거로 범위를 제한한다. 같은 출처가 확인되면 병원명 누락만으로 막지 않는다. 저장 일정·다른 문서에는 병원 일치 검증을 유지한다. 같은 묶음으로 업로드했다는 사실만으로 연결하지 않는다.
- 동봉·첨부 예약 전체라는 근거가 있으면 현재 묶음의 일정까지, 명시된 복수 검사 안내는 해당 검사 후보까지 연결할 수 있다. 반복 예약 전체는 ‘매 검사마다’ 같은 명시적 근거가 필요하다.
- AI는 범위와 대상별 원문·날짜를 인용한다. 코드는 출처, 후보 ID, 날짜·시각, 검사 부위·조영·진정 차이를 확인한다. 선택지·제외 조건·불명확한 경쟁 후보는 공통 확정으로 바꾸지 않는다.
- 기존 연결은 공통 범위가 확인될 때만 확장한다. 판단 실패로 기존 대상을 교체하거나 제거하지 않는다. 내용·조건·판독 경고와 원문 VisitPlan은 보존한다.
- 앱은 안내별 복수 대상을 저장한다. 수동 변경은 자동 결과보다 우선한다. 연결을 한 일정에서 풀면 다른 대상은 유지한다. 완료 체크는 안내 출처와 대상 일정별로 저장하며 다른 예약에 전파하지 않는다.

- 새 분석은 같은 구역의 선명한 공통 제목을 근거에 보존한다. 제목을 안내 본문과 구분하며 조건·제외·부정 문장을 제목으로 제거하지 않는다. 기존 저장 결과를 재분석하지 않는다.
- 직접 입력 일정의 `hospital`은 선택 항목이다. 기존 `place`를 병원명으로 추정하지 않으며, 병원이 비어 있으면 저장 일정 자동 연결을 제한한다.

예약·준비사항 정리:

- 표의 금식 값은 같은 열의 머리글과 행의 검사 근거를 연결한다. 단일 행의 주의사항은 원문 그대로 함께 보존한다. 잘린 값·불확실한 연결·행마다 다른 예외는 확정하지 않으며, 수납 상태만 있는 칸은 준비 행동으로 만들지 않는다.
- 날짜가 있는 실제 검사에는 시각이 없어도 일정을 남긴다. 운영시간은 예약시각으로 쓰지 않는다. 다음 진료과는 해당 예약 근거가 있을 때만 채운다.
- 같은 문서에서 날짜·검사명 또는 진료과·시각·장소·근거가 모두 같은 확정 일정만 중복 제거한다. 비어 있거나 확인이 필요한 일정, 서로 다른 표 행은 합치지 않는다. 준비사항의 대상 ID도 함께 정리한다.
- 명시된 예약일과 같은 구역의 `07시 30분`은 앞자리 0을 보존해 시각으로 읽는다. `7시 30분`, 손글씨, 다른 열·페이지, 오전·오후 충돌에는 적용하지 않는다. 판독 점수 검사는 유지한다.
- 검증된 예약일시·검사명이 여러 줄에 걸치면 해당 줄 묶음을 안내의 연결 근거로 쓴다. 목록 기호를 선택표시로 오인하거나 연결 근거를 안내 본문에 요구하지 않는다. 조건·제외 문장이 섞인 근거는 그대로 확인 대상으로 남긴다.
- 예약표의 날짜·검사명 열과 같은 행이 확인되면 체크표시가 없어도 예약 근거로 인정한다. 실제 선택지나 모호한 표시를 이 규칙으로 확정하지 않는다.
- `가능하면` 같은 권고만으로는 조건 칩을 만들지 않으며 본문은 보존한다. 동일 본문·조건·대상·근거·시점의 중복 안내는 합치되 확인 필요 상태를 유지한다.

### 안내 검증 단계

`instruction_preparation.py`에서 표 문맥·분할 문장·조건 표시를 정리한다. 이후 `instruction_review.py`는 본문을 다시 쓰지 않고 내용과 연결을 각각 검사한다.

- 내용: 인용 범위, 글자 판독, 숫자·조건·부정어·선택표시. 대상 근거의 낮은 점수를 본문 전체에 전파하지 않는다.
- 연결: 대상 ID, 검증된 대상 근거와의 일치, 적용 범위. 원문 역할을 판별하지 못한 경우는 내용 문제로 남기며 이를 곧바로 연결 충돌로 취급하지 않는다.
- `instructions[].review_details`에 `content`·`linking` 사유를 따로 반환한다. 기존 `needs_review`·`review_reason`은 호환용 요약이며 내용 사유를 우선한다. 기존 저장 결과에는 새 필드가 없어도 된다.
- 자동·수동 연결은 연결 상태만 해소한다. 내용 확인이 남으면 읽어주기·공유·체크리스트에서도 유지한다. 생활 안내에는 일정 선택을 강요하지 않는다.
