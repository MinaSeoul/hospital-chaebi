# 병원채비 API 설계서

| 항목 | 내용 |
| --- | --- |
| 프로젝트 | 병원채비 |
| 문서 번호 | API-001 |
| 버전 | 0.1 · 팀 검토 전 |
| 작성일 | 2026-11-28 |
| 기준 코드 | `server/routers/`, `server/main.py` (main, PR #27까지) |
| 운영 주소 | `https://hospitalchaebi-api.azurewebsites.net` |
| 인증 | `/api/*`는 `X-API-Key` 헤더 필수 (`/health`는 불필요) |
| 관련 문서 | [SAD](시스템아키텍처설계서-SAD.md) · [데이터 저장 설계서](데이터베이스설계서.md) · [서버 README](../../../server/README.md) |

이 문서는 현재 서버에 구현된 API를 기록한다. `POST /api/ask`(음성 질문 해석)는 아직 없다.

## 1. 공통 규격

### 1.1 요청

```
X-API-Key: <서버 API_KEY와 같은 값>
Content-Type: application/json   (파일 업로드는 multipart/form-data)
```

- 앱의 기본 주소(`EXPO_PUBLIC_API_BASE_URL`) 끝에는 `/api`를 붙이지 않는다.
- 공유 키는 개발용이며 앱 번들에 포함된다. 사용자별 접근 권한은 없다(실서비스 전 보완 필요).
- CORS는 `CORS_ORIGINS`에 적은 웹 origin만 허용한다. 허용 헤더는 `X-API-Key`, `Content-Type`.

### 1.2 오류 응답

```json
{ "error_code": "analysis_in_progress", "message": "쉬운 한국어 안내", "detail": { "operation_id": "...", "state": "calling", "retryable": false } }
```

| HTTP | 대표 `error_code` | 의미 |
| --- | --- | --- |
| 400 | `invalid_request` | 사진 없음, 11장 이상 등 |
| 401 | `unauthorized` | 키가 없거나 틀림 |
| 404 | `not_found`, `operation_not_found` | 결과·문서·요청 기록 없음 |
| 409 | `analysis_in_progress`, `operation_contended`, `not_ready` | 같은 요청이 처리 중 |
| 410 | `analysis_expired` | 논리 만료(30일) 지남 |
| 413 / 415 | `payload_too_large` / `unsupported_media_type` | 사진 한 장 10MB 초과 / JPG·PNG 아님 |
| 500 | `internal_error` | 서버 키 미설정 등 서버 설정 문제 |
| 422 | `analysis_outcome_unknown`, `vision_unreadable` | 호출 결과를 확인할 수 없음, 읽을 수 없는 문서 |
| 502 / 504 | `ocr_failed`, `upstream_failed` / `ocr_timeout`, `vision_timeout` | 외부 서비스 실패 / 시간 초과 |
| 503 | `service_unavailable`, `ocr_service_unavailable`, `vision_unavailable` | 서비스 설정·연결 문제 |

오류 `detail`에는 가능한 경우 `operation_id`, `state`, `retryable`, `failed_pages`가 들어간다. 앱은 `app/src/api/planErrors.ts`에서 이 값을 쉬운 문구와 다음 행동으로 바꾼다.

## 2. 엔드포인트 목록

| 메서드 | 경로 | 설명 | 앱 사용 |
| --- | --- | --- | --- |
| GET | `/health` | 서버 상태 `{"status":"ok"}` | — |
| POST | `/api/documents` | 가린 이미지 업로드 → 저장 → Layout OCR | 사용 |
| GET | `/api/documents/{document_id}` | 저장된 OCR 결과 조회 | 복구 시 사용 |
| POST | `/api/plans` | 문서 ID 목록으로 방문 계획(`VisitPlan`) 생성 | 사용 |
| GET | `/api/plans/{plan_id}` | 저장된 방문 계획 조회 | 사용 |
| GET | `/api/operations/{operation_id}` | 요청 처리 상태 조회 | 복구 시 사용 |
| POST | `/api/speech/tts` | 문장 → mp3 | 읽어주기에서 사용 |
| POST | `/api/speech/stt` | 음성(WAV) → 문장 | 앱 연결 전 |

## 3. 상세 명세

### 3.1 POST /api/documents

안내문 하나(여러 장)의 가린 이미지를 올리고 OCR 결과를 받는다.

| 입력(multipart) | 필수 | 규칙 |
| --- | --- | --- |
| `files` | Y | JPG·PNG, 1~10장, 한 장 10MB 이하 |
| `document_type` | N | 문서 종류 힌트 |

응답 200:

```json
{
  "document_id": "ocr_<64자리 해시>",
  "processing_status": "succeeded | partial | failed",
  "needs_review": false,
  "pages": [
    { "page": 1, "processing_status": "succeeded",
      "ocr_input": { "ocr": { "model_id": "prebuilt-layout", "text": "..." }, "quality": { "needs_review": false } },
      "error": null }
  ]
}
```

- 같은 이미지·설정이면 같은 `document_id`를 돌려주고, 이미 성공한 페이지는 다시 인식하지 않는다.
- 일부 페이지만 실패하면 `partial`과 페이지별 `error`를 돌려준다. 모두 실패하면 502/504와 `detail.failed_pages`.
- 처리 중인 같은 요청이 있으면 409.

### 3.2 GET /api/documents/{document_id}

저장된 OCR 결과(3.1과 같은 형태)를 돌려준다. 만료되면 410.

### 3.3 POST /api/plans

```json
{ "document_ids": ["ocr_...", "ocr_..."] }
```

| 규칙 | 값 |
| --- | --- |
| 문서 수 | 1~10 (중복 ID는 하나로) |
| Vision 동시 호출 | 프로세스당 2개, 요청 전체 예산 75초, SDK 재시도 0 |
| 결과 재사용 | 같은 문서·배포·프롬프트·스키마·검증 정책이면 기존 결과를 바로 반환 |

응답 200은 `VisitPlan`(4절). 오류는 401·404·409·422·502·503·504.

처리 상태(`operations` 기록):

| 상태 | 응답 | 앱 동작 |
| --- | --- | --- |
| `preparing` / `calling` | 409 | 잠시 뒤 상태 조회 |
| `retryable` | 오류 + `retryable: true` | 같은 POST 재시도 |
| `persisting` | 오류 + `retryable: true` | 같은 POST로 저장만 재시도 |
| `completed` | 200 | 결과 사용 |
| `uncertain` | 422 | 자동 재호출 안 함. 운영자 확인 필요 |
| `expired` | 410 | 다시 찍기 안내 |

### 3.4 GET /api/plans/{plan_id}

저장된 `VisitPlan`을 돌려준다. 없으면 404, 만료되면 410. 예시 ID `EX_NORMAL_001`은 Azure 설정 없이도 조회된다.

### 3.5 GET /api/operations/{operation_id}

```json
{ "operation_id": "...", "result_id": "plan_... | null", "created_at": "...", "updated_at": "...",
  "expires_at": "... | null", "state": "completed", "retryable": false, "requires_reconciliation": false }
```

조회만 하며 AI를 호출하거나 상태를 바꾸지 않는다.

### 3.6 POST /api/speech/tts

| 입력(JSON) | 필수 | 규칙 |
| --- | --- | --- |
| `text` | Y | 500자 이하 |
| `rate` | N | `slow` · `normal`(기본) · `fast` |
| `voice` | N | `female`(기본) · `male` |

응답 200 `audio/mpeg`. 같은 요청은 서버 메모리 캐시(최대 32MB)에서 돌려준다. 오류 `invalid_rate`, `invalid_voice` 등.

### 3.7 POST /api/speech/stt

| 입력(multipart) | 규칙 |
| --- | --- |
| `audio` | PCM WAV 16kHz, 2MB·30초 이하 |

응답: 인식 문장, 엔진, 처리 시간. 질문 의도 해석과 앱 연결은 아직 없다.

## 4. VisitPlan 응답 스키마 (요약)

전체 정의는 `server/schemas/visit_plan.py`, 앱 타입은 `app/src/types/visitPlan.ts`, 예시는 `schema/examples/`에 있다.

```
VisitPlan
├─ schema_version, document_id
├─ document: doc_type, source_type, hospital, pages[{number, masked_image_id}], completeness(complete|missing_pages), group_id
├─ events[]: event_id, kind, fields{date, department, exam_name, location, ...}, times[{kind, start, end}]
├─ instructions[]: instruction_id, category(arrival|fasting|medication|bring|caution|care), text, applies_to, condition, timing
├─ contacts[]: label, value
└─ evidence[]: id, page, text, bbox(가림 이미지 기준 0~1), source
```

모든 추출 값에는 `confidence`, `status`, `evidence_ids`, `needs_review`, `review_reason`이 붙는다. 값이 여러 가지로 읽히면 `candidates[]`(값, 원문, 표시 종류: printed·handwritten·checkbox·crossed_out)를 함께 준다.

## 5. 버전과 변경 원칙

- 스키마 버전은 `schema_version = "1.0"`. `candidates`는 선택 필드로 추가했으며 v1.1 확정은 팀 합의 전이다.
- 응답 필드를 바꾸면 `server/schemas/visit_plan.py`, `app/src/types/visitPlan.ts`, `schema/examples/`, 앱 화면 모델 테스트를 함께 고친다.
