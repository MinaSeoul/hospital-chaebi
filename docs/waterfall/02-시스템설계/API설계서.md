# 병원채비 API 설계서

2026-12-05 선택 확장 작업본: `POST/GET /api/plans`의 VisitPlan에 `retention?: { policy, basis, anchor_date, expires_at }`을 추가했다. 서버 설정이 켜진 신규 결과만 제공하며 구형 필드는 유지한다. 날짜 수정 API는 미구현이다. 규격 확정·배포·Azure 검증은 별도이며 [상세 규칙](../../event-retention.md)을 따른다.

| 항목 | 내용 |
| --- | --- |
| 프로젝트 | 병원채비 |
| 문서 번호 | API-001 |
| 버전 | 0.1 · 팀 검토 전 |
| 작성일 | 2026-11-28 |
| 기준 코드 | `server/routers/`, `server/main.py` (main `e9bda5f` 및 2026-12-01 로컬 통합본, 미배포) |
| 운영 주소 | `https://hospitalchaebi-api.azurewebsites.net` |
| 인증 | `/api/*`는 `X-API-Key` 필수. 문서·계획·작업·이미지는 기기 소유권도 검사 (`/health`는 불필요) |
| 관련 문서 | [SAD](시스템아키텍처설계서-SAD.md) · [데이터 저장 설계서](데이터베이스설계서.md) · [서버 README](../../../server/README.md) |

이 문서는 현재 서버에 구현된 API를 기록한다. `POST /api/ask`(음성 질문 해석)는 아직 없다.

## 1. 공통 규격

### 1.1 요청

```
X-API-Key: <서버 API_KEY와 같은 값>
X-Device-Token: <앱 보안 저장소의 기기 토큰>
Content-Type: application/json   (파일 업로드는 multipart/form-data)
```

- 앱의 기본 주소(`EXPO_PUBLIC_API_BASE_URL`) 끝에는 `/api`를 붙이지 않는다.
- 공유 키는 개발용이며 앱 번들에 포함된다. 문서·계획·작업·이미지 조회는 업로드 기기의 토큰 해시로 소유권을 검사한다. 앱은 이미지 조회에도 `deviceRequestHeaders()`를 사용한다.
- `REQUIRE_DEVICE_TOKEN=false`에서는 구형 무토큰 자료의 기존 접근을 유지한다. 토큰으로 생성한 자료는 이 설정과 무관하게 소유권을 검사한다. `true`이면 무토큰 요청은 401, 소유권 없는 구형 자료는 404다.
- CORS는 `CORS_ORIGINS`에 적은 웹 origin만 허용한다. 허용 헤더는 `X-API-Key`, `X-Device-Token`, `Content-Type`.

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
| GET | `/api/documents/{document_id}/pages/{page}/image` | 소유권·만료 확인 후 가림 JPEG 조회 (1~10쪽) | 기기 사진 누락·손상 시 사용 |
| POST | `/api/plans` | 문서 ID 목록으로 방문 계획(`VisitPlan`) 생성 | 사용 |
| GET | `/api/plans/{plan_id}` | 저장된 방문 계획 조회 | 사용 |
| POST | `/api/plans/{plan_id}/links` | 준비 안내와 기기 일정 비교 | 자동 연결 시 사용 |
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

### 준비 안내 연결 API (2026-11-30)

`POST /api/plans/{plan_id}/links`: API 키·기기 소유권·계획 만료를 확인한 뒤 캐시를 조회하거나 AI를 호출한다. 입력은 `today`, 기기 일정 `candidates[]`, 선택 제외 `excluded_keys[]`다. 출력은 안내별 자동 연결/확인/미연결과 대상 키·리비전·근거 ID다. VisitPlan을 변경하지 않으며 연결 저장은 기기에서 수행한다. 후보 제한·인용 검증·오류·캐시 규칙은 `server/README.md`의 준비 안내 연결 절을 따른다.

### 준비 안내 공통 범위 (2026-11-30)

`POST /api/plans/{plan_id}/links`는 안내별 `targets: [{key, revision}]`를 반환한다. 대상 하나일 때만 `target_key`·`target_revision`도 반환한다. `unchanged`는 기존 연결 유지다. 요청 형식과 인증·만료 처리는 동일하다.

공통 범위는 원문 문서, 명시된 동봉 묶음, 명시된 검사들, 명시된 반복 검사로 구분한다. 대상별 인용·예약일과 페이지 출처를 검증한다. 서로 다른 날짜의 근거를 합쳐 적용하지 않는다. 원문 VisitPlan은 변경하지 않고 연결 정보만 기기에 저장한다.

### 준비 안내 확인 상태 (2026-12-01)

`instructions[].review_details`를 선택 필드로 추가한다. 내용 판독·의미 검증과 일정 연결을 독립적으로 저장한다.

```json
{
  "needs_review": true,
  "review_reason": "low_confidence",
  "review_details": {
    "content": "low_confidence",
    "linking": "unclear_event_link"
  }
}
```

각 값은 확인 사유 또는 `null`이다. `needs_review`는 두 상태 중 하나라도 확인이 필요한지, `review_reason`은 내용 사유를 우선한 요약이다. 내용이 맞고 연결만 미정이면 `content: null`이며 앱은 일정 선택만 요청한다. 연결 완료로 내용 경고를 지우지 않는다. 기존 결과는 `review_details` 없이도 읽으며 기존 요약 사유로 표시한다. 인증·만료·이미지 조회 규격은 바꾸지 않는다. 팀 규격 반영과 실기기 수용 검증은 별도다.


### 준비 안내 적용 여부 (2026-12-03)

`POST /api/plans/{plan_id}/links` 후보에 선택 필드 `department`, `identity_confirmed`를 추가한다. 날짜 확정과 검사·진료 식별을 구분한다. 구형 요청은 `confirmed`로 식별 여부를 판단한다. 응답 `not_applicable`은 전체 후보와 대조한 결과 해당 검사가 없다는 뜻이다. 원문 근거 ID를 반환하고, 후보 변경 시 재비교한다. 원문 VisitPlan·인증·기기 소유권·만료 처리는 유지한다. 앱과 서버를 함께 반영해야 새 표시를 사용할 수 있다.

### 다른 일정 확인과 종류 비교 (2026-12-06)

`POST /api/plans/{plan_id}/links` 후보에 선택 필드 `category`(`clinic`·`exam`·`surgery`·`admission`·`unknown`)를 추가한다. 구형 요청에 없으면 서버가 일정 이름으로 정한다. 응답 안내별로 `event_category`(원문 근거가 있을 때만, 없으면 `unknown`)와 `ranked_keys`(같은 종류에서 권하는 일정, 비슷한 순)를 추가한다. 현재 안내문 밖의 일정이 대상이면 `automatic` 대신 `confirm`과 `reason=confirm_other_schedule`을 반환하고, 종류가 다른 대상만 지지되면 `category_mismatch`를 반환한다. 비교 정책은 `preparation-links-7`로 올려 이전 캐시를 쓰지 않는다. 앱은 서버가 `automatic`을 보내도 다른 안내문·직접 입력 일정에는 자동 연결하지 않는다. VisitPlan을 바꾸지 않으며 인증·소유권·만료 처리는 같다.
