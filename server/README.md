# 병원채비 API

Python 3.11 이상. 저장소 루트에서 실행.

## 실행

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r server/requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn server.main:app --host 127.0.0.1 --port 8000 --reload --env-file .env
```

macOS·Linux에서는 `.venv/bin/python` 사용. 실기기 연결 시 `--host 0.0.0.0`과 PC의 접근 가능한 주소 사용.

설정은 루트 `.env` 또는 프로세스 환경변수로 전달한다. 로컬 `.env`는 Uvicorn의 `--env-file`로 읽으며 변경 후 재시작한다.

| 환경변수 | 용도 |
| --- | --- |
| `API_KEY` | `/api/*`의 `X-API-Key` 인증 |
| `BLOB_CONNECTION_STRING` | 비공개 `uploads` 컨테이너 접근 |
| `DI_ENDPOINT`, `DI_KEY` | Document Intelligence Layout 분석 |
| `CORS_ORIGINS` | 허용할 웹 origin. 쉼표 구분, 기본값 없음 |
| `PLAN_EXAMPLE_PATH` | 예시 JSON 경로 변경 시 지정 |

`/health`는 인증 없이 `{"status":"ok"}`를 반환한다. `/docs`에서 API를 실행할 수 있다.

## 문서 업로드·OCR

`POST /api/documents`: 가린 JPG·PNG → Blob 저장 → Layout 분석 → OCR JSON 저장.

- `files`: 같은 안내문의 페이지 순서대로 전달. 최대 10장, 장당 10MB.
- `document_type`: 선택 항목. 서로 다른 안내문은 별도 요청으로 등록.
- Swagger: `POST /api/documents` → `Try it out` → 파일 선택 → `x-api-key` 입력 → `Execute`.

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/documents -H "X-API-Key: <API_KEY>" -F "files=@eval/fixtures/appointment_sample.png" -F "document_type=appointment"
```

| 응답 필드 | 내용 |
| --- | --- |
| `document_id`, `document_type` | 문서 식별값·종류 |
| `processing_status` | `succeeded`, `partial`, `failed` |
| `needs_review` | 인식 오류·불확실성·빈 문서 확인 여부 |
| `pages[]` | 업로드 순서. `file_id`, `page`, `image_ref`, 이미지 크기 |
| `pages[].ocr_input` | OCR 원문·근거 위치·표·체크 표시·검토 항목. 실패 시 `null` |
| `pages[].processing_status`, `pages[].error` | 페이지별 상태·오류 |

저장 이미지와 OCR 입력은 같은 JPEG 바이트를 사용한다. 근거의 페이지 번호는 업로드 순서이며 근거 ID는 파일별로 구분한다. ID 내부 형식은 파싱하지 않는다.
Custom 모델은 호출하지 않는다(`field_extraction.status=not_run`). 원시 Azure 응답은 별도 저장하지 않는다(`ocr.raw_result_ref=null`).

OCR은 요청당 최대 2장씩 병렬 처리하며 전체 제한은 60초다. 분석 접수의 429와 결과 조회의 일시적 오류는 HTTP 요청별 최대 2회 재시도하고 `Retry-After`를 따른다. 재시도 대기도 60초 제한에 포함된다.
결과 조회는 기존 분석 ID를 사용한다. 접수 여부가 불분명한 POST 연결 오류·5xx와 인증·입력 오류는 자동 재전송하지 않는다. 로컬 대기 취소는 Azure에 접수된 분석의 취소를 의미하지 않는다.

| HTTP 상태 | 처리 결과 |
| --- | --- |
| 200 | 전체 성공 또는 `partial`. 후속 해석에서 페이지별 상태·`needs_review` 확인 |
| 502 / 504 | 전체 실패 / 시간 초과를 포함한 전체 실패. `detail.document_id`로 오류 결과 조회 |
| 503 | OCR·저장소 설정 누락 또는 저장소 연결 실패 |

페이지 오류: `ocr_throttled`, `ocr_access_denied`, `ocr_connection_failed`, `ocr_service_unavailable`, `ocr_failed`, `ocr_timeout`, `invalid_ocr_result`.
OCR 오류 로그는 문서 ID·페이지·오류 종류·HTTP 상태·Azure 오류 코드·요청 ID만 기록한다.

저장 경로는 비공개 `uploads/<document_id>/p01.jpg`, `uploads/<document_id>/ocr.json`. `uploads` 컨테이너는 사전 생성이 필요하다. 응답에 공개 URL·SAS 토큰을 포함하지 않는다.

- 결과 조회: `GET /api/documents/{document_id}` (`X-API-Key` 필요)
- 서버 내부 조회: `server.services.blob.load_document(document_id)`
- 후속 해석 입력: `pages[].ocr_input`, 이미지 참조: `pages[].image_ref`

## 음성 인식

`POST /api/speech/stt`: multipart `audio`와 `X-API-Key` 전달. 한국어 PCM WAV(16kHz·16비트·모노), 최대 30초·2MB. M4A·MP3는 변환이 필요하다. 음성 파일은 Blob에 저장하지 않는다.

| 환경변수 | 기본값·용도 |
| --- | --- |
| `STT_PROVIDER` | `azure`(기본) 또는 `faster-whisper` |
| `SPEECH_KEY`, `SPEECH_REGION` | Azure 사용 시 필수 |
| `WHISPER_MODEL` | 기본 `small`. `tiny`, `base`, `medium`, `large-v2`, `large-v3`, `large-v3-turbo`, `turbo` 지원 |
| `WHISPER_MODEL_DIR` | 기본 `data/models/whisper`. 모델별 하위 폴더 |

Azure 패키지는 기본 의존성에 포함된다. Whisper는 추가 의존성과 모델이 필요하다.

```powershell
.\.venv\Scripts\python.exe -m pip install -r server/requirements-whisper.txt
.\.venv\Scripts\python.exe eval/run_stt.py --prepare-whisper
curl.exe -X POST http://127.0.0.1:8000/api/speech/stt -H "X-API-Key: <API_KEY>" -F "audio=@data/stt-samples/question.wav"
```

`STT_PROVIDER=faster-whisper` 설정 후 서버를 재시작하면 같은 API에서 Whisper를 사용한다. 모델 변경 시 `WHISPER_MODEL` 수정 → `--prepare-whisper` 실행 → 서버 재시작.
Whisper는 CPU·INT8·4스레드로 실행하며 모델을 프로세스 안에서 재사용한다. API 요청 중 모델 다운로드나 다른 엔진으로의 자동 전환은 하지 않는다.

응답: `text`, `language`, `provider`, `model`, `status`, `audio_duration_seconds`, `processing_ms`.
`status`는 `recognized` 또는 `no_match`이며 미인식 시 `text`는 빈 문자열이다. `processing_ms`는 최초 모델 로딩을 포함한 인식 시간으로 HTTP 업로드 시간은 제외한다.

처리 오류는 `error_code`, `message`, `detail`을 반환한다. 400: 누락·손상, 413: 크기·길이 초과, 415: 형식 오류, 502: 엔진 실패, 503: 설정·모델 미준비 또는 처리 중, 504: 시간 초과.
프로세스당 한 건을 처리한다. 시간 제한은 60초이며 취소 후 네이티브 연산이 종료될 때까지 처리 슬롯을 유지한다. 임시 업로드 파일은 요청 종료 시 닫는다.

엔진 비교 실행: [eval/README.md](../eval/README.md#stt). 질문 해석·일정 조회는 별도 기능이다.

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

## 앱 연결

```dotenv
EXPO_PUBLIC_API_BASE_URL=http://<서버 주소>:8000
EXPO_PUBLIC_API_KEY=<서버 API_KEY와 같은 값>
EXPO_PUBLIC_USE_MOCK=false
```

기본 주소 끝에 `/api`를 붙이지 않는다. 현재 공유 API 키는 개발용 인증이며 사용자별 문서 접근 권한은 분리하지 않는다. `EXPO_PUBLIC_*` 값은 앱에 포함된다.

`GET /api/plans/{plan_id}`는 `schema/examples/EX_NORMAL_001_v1_final_evidence_review.json` 예시를 반환한다. 키 오류는 401, 없는 ID는 404, 예시 로드·검증 실패는 500이다.
업로드 이후 `POST /api/plans`로 Vision 해석·일정을 생성하는 단계와 앱의 녹음·STT 호출은 별도 연결 대상이다.

## 배포·검증

배포 루트는 저장소 루트다. `requirements.txt`, `server/`, `schema/examples/EX_NORMAL_001_v1_final_evidence_review.json`을 포함한다.
App Service는 Linux / Python 3.11, 소스 원격 빌드는 `SCM_DO_BUILD_DURING_DEPLOYMENT=true`를 사용한다.

```bash
python -m uvicorn server.main:app --host 0.0.0.0 --port 8000
```

키·연결 문자열은 App Service 환경변수로 설정한다. `.env`, `.venv`, `.git`, 로컬 입력·결과를 담은 `data/`는 배포 패키지에서 제외한다.
Whisper 사용 시 추가 의존성과 지정한 모델 디렉터리를 별도 배치한다.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s server/tests -v
.\.venv\Scripts\python.exe -m unittest discover -s eval -p "test_*.py" -v
```

자동 테스트는 가상 입력·모의 저장소·모의 음성 엔진을 사용하며 외부 API나 모델 다운로드를 실행하지 않는다.

