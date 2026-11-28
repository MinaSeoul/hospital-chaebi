# 병원채비 서버 API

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
`/api/plans/EX_NORMAL_001`은 `X-API-Key` 헤더가 필요합니다.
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
EXPO_PUBLIC_API_BASE_URL=https://hospitalchaebi-api.azurewebsites.net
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

- 인증: 기존 `X-API-Key`. 별도 키나 공개 Blob 주소를 만들지 않는다.
- `document_id`와 `page`: 업로드 응답의 문서 ID와 원래 페이지 번호(1~10).
- 응답: 저장된 가림 JPEG 그대로. `Cache-Control: private, no-store`.
- 오류: 인증 실패 401, 문서·사진 없음 404, 기존 보관 정책에 따른 만료 410(`analysis_expired`), 저장소·메타데이터 오류 503. 오류 본문은 기존 공통 형식을 유지한다.
- 기존 문서·파일 조회 함수의 만료 검사를 사용한다. 별도 보관 기간이나 기기 소유권 검사는 추가하지 않았다. 기기 인증을 도입할 때는 공통 문서 라우터에 함께 적용해야 한다.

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
| `CORS_ORIGINS` | 선택. Expo 웹을 사용할 때 실제 origin을 쉼표로 구분 |
| `PLAN_EXAMPLE_PATH` | 기본 배포 구조에서는 미설정. 파일 위치를 바꾼 경우에만 절대 경로 지정 |

기본 경로는 Python 파일 위치 기준이므로 실행 디렉터리에 의존하지 않습니다.
예시 JSON은 기존 `schema/examples/` 파일을 그대로 포함합니다. 실행 경로를 `/home/site/wwwroot`로 고정하지 않습니다.
`server/`만 단독 배포하면 예시 JSON이 누락되므로 위 구조를 유지해야 합니다.
배포 패키지에 `.venv/`, `.git/`, 실제 키를 담은 `.env` 파일은 포함하지 않습니다.
`/health`와 기존 예시 GET은 Azure 서비스 설정 없이 동작합니다. 실제 문서·계획 API는 아래 환경변수가 필요합니다. Speech 설정과 실행은 [OCR·STT 실행 방법](../eval/README.md)을 참고합니다.

## GitHub Actions 배포

`.github/workflows/deploy-api.yml`은 `main`에 서버·예시 JSON·의존성·워크플로 변경이 push되거나 `main`에서 수동 실행되면 기존 웹앱에 배포합니다.
워크플로를 반영한 push부터 자동 실행될 수 있으므로 반영 전에 검토합니다.

Ubuntu / Python 3.11에서 의존성을 설치하고 API 테스트를 실행한 후, `tools/package_api.py`의 명시적 목록에 있는 런타임 파일만 ZIP으로 만듭니다.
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
- 날짜는 인용 원문에 연·월·일이 명시되고 값이 일치해야 합니다. 시각은 명시된 시계 시각만 해석하며 오전/오후를 추측하거나 상대 시간을 계산하지 않습니다. 입증되지 않은 날짜·시각은 null입니다.
- `오후3시15분~3시30분`은 같은 범위의 오후를 양 끝에 적용합니다. `3시~4시`, 오전·오후 또는 날짜 경계가 불명확한 범위는 확정하지 않습니다. 다른 문장의 오전·오후는 가져오지 않으며 기존 24시간 표기와 OCR 점수 검증은 유지합니다.
- `약·경·쯤·예상`이 붙은 시각은 확정 예약과 구분합니다. 안내로 보존하고, 시각 필드에 남는 경우에도 확인 대상으로 처리합니다. 인용문에서 수식어를 빼도 해당 근거의 시각을 대조합니다.
- 진료 후 안내의 현재 진료일은 예약 날짜와 구분합니다. 현재 진료일로만 만든 진료 일정을 제외하고 검사·다음 예약의 공란 날짜에 복사하지 않습니다. 별도의 예약 근거가 있으면 유지합니다.
- Vision 내부 `basis`·`basis_evidence_ids`는 예약과 선택된 검사의 근거를 구분합니다. 선택된 검사는 날짜 없이도 유지하며, 같은 검사라도 당일·다음 방문 전 등 시행 시점이 다르면 분리합니다. 선택 관측의 상태·대상·위치를 검증하고 불확실한 값은 확인 대상으로 남깁니다. 공개 VisitPlan 형식은 유지합니다.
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
- Vision 내부 응답은 안내 근거를 `body_evidence_ids`(본문), `condition_evidence_ids`(조건·예외), `context_evidence_ids`(대상 검사·날짜·장소), `selection_evidence_ids`(선택표시)로 나눕니다. 네 목록의 합집합은 전체 `evidence_ids`와 같아야 합니다. 본문에 포함된 조건만 역할 중복을 허용합니다. 조건은 인용한 원문과 대조하고 본문에도 보존합니다.
- 대상 근거는 연결된 일정의 검증된 값 전체와 같은 이미지에서 일치해야 본문과 분리합니다. 조건 없는 `<검사명> 안내문` 제목도 대상 근거로 인정합니다. 조건·안내 문구를 대상으로 분류해 제외하지 않습니다. 선택은 이미지 판독 결과와 글자 근거로 검증하며 OCR 표시 ID는 필수가 아닙니다. 공개 VisitPlan에는 역할 필드를 추가하지 않으며 원문·좌표·근거 ID를 유지합니다. 역할 목록이 없는 구형 응답은 기존 검증 경로를 사용합니다.
- 모델에 전달하는 본문 줄·표 셀은 길이로 자르지 않습니다. 긴 문단 끝의 조건·예외까지 전달하며, 변경된 추출 규격은 새 Vision 호출에 적용합니다. 추가 LLM 호출이나 OCR 점수 기준 변경은 없습니다.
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

결과·체크포인트·이미지의 논리 만료는 30일입니다(`RESULT_RETENTION_SECONDS`, 앱 `RECOVERY_MAX_AGE_MS`와 같은 값). 이 기간이 지나면 조회 시 410 `analysis_expired`를 반환합니다. 이미 저장된 결과는 저장할 때 정해진 만료 시각을 그대로 따릅니다. Azure 수명 주기 규칙이나 실제 삭제 작업은 이번에 적용하지 않았습니다. 운영 배포 전에 기간을 합의하고 payload/이미지 물리 삭제 정책을 맞춰야 합니다. operations/analysis-history/result-index는 payload보다 오래 보존해야 하며 컨테이너 전체를 보관 기간 후 삭제하는 규칙을 적용하면 안 됩니다. 구형 결과의 최초 재사용 시 생성 시각을 알 수 없어 논리 만료를 등록 시점부터 계산합니다. 구형 이미지/결과 마이그레이션도 배포 전에 결정해야 합니다.

신규 `uploads/<document_id>/pNN.jpg`와 `uploads/<document_id>/ocr.json`에는 Blob 인덱스 태그 `retention_class=payload_7d`를 저장합니다. operation journal, intent, 결과 인덱스, 체크포인트, legacy 요청 및 `results` 컨테이너에는 이 태그를 적용하지 않습니다. 기존 uploads payload 태그 보정은 기본 dry-run인 아래 도구로 대상 확인 후에만 실행합니다. 도구는 Blob을 이동하거나 삭제하지 않으며 기존 태그를 보존합니다.

```bash
python tools/backfill_upload_retention_tags.py
python tools/backfill_upload_retention_tags.py --apply
```

Azure 수명 주기 규칙 활성화는 별도 운영 작업입니다. 진료 정보가 들어 있어 삭제 대상에 넣어야 하는 경로는 `uploads/<document_id>/`(가림 이미지·OCR 결과), `uploads/page-checkpoints/`(OCR 재시도용 성공 페이지), `uploads/staged-results/`(OCR 저장 복구용 사본), `results/plans/`(일정 결과), `results/staged-results/`(저장 복구용 사본), `results/vision-results/`(문서별 Vision 해석 결과)입니다. `results/`의 경로와 `uploads/staged-results/`에는 보관 태그가 없으므로 경로 기준 규칙이 필요합니다. 태그 기반 규칙은 `uploads/`와 `retention_class == payload_7d`를 함께 필터로 사용하고, 삭제 시점은 보관 기간(30일)에 맞춰야 합니다. 태그 이름의 `7d`는 처음 정한 기간에서 온 이름이며, 기존 Blob 태그와 맞추기 위해 이름은 바꾸지 않습니다.

단순 결과 파일 유실은 만료 전 체크포인트에서 복구됩니다. 개인정보 삭제 요청에는 결과뿐 아니라 체크포인트/이미지도 삭제하고 만료 tombstone을 남기는 별도의 삭제 절차가 필요합니다. 현재 삭제 API/정리 worker는 제공하지 않습니다. 상태 기록, intent, 인덱스, 결과, 체크포인트가 모두 지워지면 과거 호출을 식별할 수 없어 중복 비용을 막을 수 없습니다. 운영자가 uncertain을 풀 때 공급자 처리/과금 내역을 확인하고 결정해야 하며 claim만 삭제해서는 안 됩니다.

Vision 동시성 2개 제한은 프로세스 단위입니다. 여러 인스턴스 전체의 TPM/RPM 제한은 별도 설계가 필요합니다. 요청 전체 Vision 예산은 75초이며 대기 작업은 취소하고 SDK 재시도는 0으로 강제합니다. 타임아웃이 이미 전송한 요청의 과금을 취소하지는 않습니다. 다중 인스턴스 동시성은 ETag CAS/불변 생성 테스트로 검증했으며 실제 Azure 장애·동시성 검증은 수행하지 않았습니다.

오프라인 검증 명령은 `python tools/run_offline_checks.py`, `python -m pip check`, `python tools/package_api.py --output data/build/hospitalchaebi-api.zip`이다. 실행기는 서비스 환경변수와 외부 DNS·소켓을 차단하고 OCR·Vision·Blob 경계만 합성 데이터로 대체한다. 실제 모델 정확도는 별도 데이터로 평가한다.

## 환경변수와 배포 전 합의

- 기본: API_KEY, CORS_ORIGINS
- 문서: BLOB_CONNECTION_STRING, DI_ENDPOINT, DI_KEY
- 계획: AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_KEY, AZURE_OPENAI_DEPLOYMENT
- 선택: VISION_TIMEOUT_SECONDS, VISION_MAX_COMPLETION_TOKENS, VISION_IMAGE_DETAIL. HTTP 경로는 전체 예산과 무재시도를 우선합니다.

서비스 SDK는 import만으로 Azure를 호출하지 않습니다. 서버는 `.env`를 자동 로드하지 않습니다. 기존 평가 CLI의 `run_layout.py`는 루트 `.env`, `run_vision.py`는 `server/.env`를 읽으며 실제 호출하므로 무료 검증 명령에 포함하지 않습니다.

`candidates`는 PR의 선택적 확장을 보존했으며 schema_version 1.0도 유지했습니다. JSON v1.1을 팀 합의 완료로 선언하지 않습니다. 후보 표시·새 review_reason 문구·앱의 예약/도착 시각 우선순위는 앱 담당과 합의해야 합니다. 문서 간 일정 중복 제거/의미적 충돌 통합은 기존 Vision 구현 범위 밖입니다.

`offline-server-ci.yml`은 PR에서 비밀정보/클라우드 권한 없이 Python 3.11 오프라인 검사만 수행하도록 추가했습니다. 실제 GitHub Actions는 실행하지 않았습니다. 기존 deploy-api.yml은 main push 시 자동 배포하므로 운영 반영은 별도로 결정해야 합니다.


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
- 단어별 결과는 `quality.low_confidence_words[].recheck`, 페이지별 실행·보류 통계는 `quality.recheck_summary`에 기록한다. 저장된 OCR을 재사용할 때는 재호출하지 않는다.

## 준비 안내 연결

- 같은 분석 요청에서 검증된 검사명·제목·구역·조건으로 일정 하나가 특정되는 준비사항만 자동 연결한다. 다른 병원, 같은 검사의 복수 예약, 불명확한 조건·선택표시, 생활 안내는 자동 연결하지 않는다. 기존 명시적 복수 연결은 유지한다.
- 오전·오후 조건은 확인된 예약 시각과 대조한다. 상대 준비 시점, 조건·예외·부정어와 근거는 그대로 보존한다. 일정 연결로 판독·해석 경고를 해제하지 않는다.
- 예약이 없고 명확한 검사·시술·수술·퇴원 후 안내만 있으면 `care_guide`로 분류하며 예약 연결을 요구하지 않는다.
- 공개 VisitPlan은 유지한다. 기기에 저장된 별도 일정의 자동 연결과 기존 결과의 소급 재분석은 지원하지 않는다.
