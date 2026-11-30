# 병원채비 시스템 아키텍처 설계서 (SAD)

| 항목 | 내용 |
| --- | --- |
| 프로젝트 | 병원채비 |
| 문서 번호 | SAD-001 |
| 버전 | 0.1 · 팀 검토 전 |
| 작성일 | 2026-11-28 |
| 기준 코드 | `feature/ui-screen-implementation`(PR #30) + `main`(PR #27까지) |
| 관련 문서 | [SRS](../01-요구사항분석/요구사항명세서-SRS.md) · [API 설계서](API설계서.md) · [데이터 저장 설계서](데이터베이스설계서.md) · [화면설계서](화면설계서.md) · [서버 README](../../../server/README.md) |

이 문서는 현재 코드에 구현된 구조를 기록한다. 계획이나 미결 사항은 따로 표시한다.

## 1. 아키텍처 개요

| 항목 | 선정 | 근거 |
| --- | --- | --- |
| 형태 | 모바일 앱 + 단일 API 서버(모놀리식) | 수업 프로젝트 규모. 앱은 Azure 키를 갖지 않고 서버만 호출한다 |
| 통신 | HTTPS REST(JSON, multipart) | 앱 요청은 업로드·분석·조회로 단순하다 |
| 배포 | Azure App Service(Linux, Python 3.11) | 팀 Azure 구독 사용. `main` 병합 시 GitHub Actions로 자동 배포 |
| 사용자 데이터 | 로그인 없이 기기에 저장 | 서버에 계정·사용자별 일정을 두지 않는다(NFR-002) |

### 1.1 설계 원칙

1. **원본은 기기를 떠나지 않는다.** 개인정보는 기기 안에서 OCR·바코드 인식으로 찾아 가리고, 가린 이미지만 서버로 보낸다.
2. **AI 결과는 원문으로 검증한다.** Vision 모델이 만든 값은 Python 검증을 거치고, 근거가 없거나 불확실한 값은 `needs_review`로 남긴다.
3. **같은 요청에 두 번 과금하지 않는다.** 이미지·설정 해시로 결과를 재사용하고, 호출 상태를 기록해 중복 호출을 막는다.
4. **서버 보관은 짧게.** 결과·이미지는 논리 만료 30일 뒤 조회할 수 없다.

## 2. 시스템 구성도

```mermaid
flowchart LR
    subgraph Device[iPhone · Android]
        APP["Expo 앱<br/>(React Native)"]
        LOCAL[("앱 전용 폴더<br/>일정 · 결과 · 체크 · 알림 · 가린 사진")]
        OS["OS 기능<br/>문서 스캐너 · 기기 OCR · 달력 · 알림 · TTS · 공유 창"]
    end
    subgraph Azure
        API["FastAPI 서버<br/>App Service hospitalchaebi-api"]
        BLOB[("Blob Storage<br/>uploads · results")]
        DI["Document Intelligence<br/>Layout OCR"]
        AOAI["Azure OpenAI<br/>Vision 해석"]
        SPEECH["Azure AI Speech<br/>TTS · STT"]
    end
    KAKAO["카카오톡 앱"]

    APP <--> LOCAL
    APP <--> OS
    APP -->|"X-API-Key · 가린 이미지만"| API
    API <--> BLOB
    API --> DI
    API --> AOAI
    API --> SPEECH
    OS -->|일반 텍스트| KAKAO
```

## 3. 구성 요소

### 3.1 모바일 앱 (`app/`)

| 영역 | 위치 | 책임 |
| --- | --- | --- |
| 화면 | `app/src/app/` (Expo Router 파일 기반) | 홈·달력·보관함·설정 탭, 촬영·가림·전송, 일정표·상세·확인·공유 |
| 촬영 | `features/documentCapture`, `modules/document-scanner` | 기기 문서 스캐너·앨범 선택, 같은 안내문 묶기 |
| 개인정보 가림 | `features/redaction`, `modules/document-barcodes` | 기기 OCR(`react-native-nitro-ocr`)·바코드로 개인정보 후보 탐지, 사용자 수정, 가림 이미지 생성 |
| 서버 호출 | `src/api/` | 업로드·계획 생성·조회, 요청 복구 기록(`request-recovery.json`), 오류 문구 변환 |
| 결과 표시 | `features/plan` | `VisitPlan` → 화면 모델(`viewModel.ts`), 확인 필요·후보·사용자 수정값 반영 |
| 일정 관리 | `features/schedule`, `features/checklist` | 직접 입력 일정, 등록·합치기·연결, 체크 상태 저장 |
| 알림·달력 | `features/reminders`, `features/calendar` | 로컬 알림 예약·갱신, 휴대폰 달력 등록 |
| 보관함 | `features/archive` | 안내문 상태 정리, 가린 사진 30일 보관 |
| 공유 | `features/share` | 공유 문구 생성, OS 공유 창(`Share.share`) 호출 |

기술: React Native 0.88, Expo SDK 58, TypeScript, Expo Router, expo-file-system, expo-calendar, expo-notifications, expo-speech.

### 3.2 API 서버 (`server/`)

| 영역 | 위치 | 책임 |
| --- | --- | --- |
| 진입점 | `server/main.py` | 라우터 등록, `X-API-Key` 검사, CORS, `/health` |
| 문서 | `routers/documents.py`, `services/layout_ocr.py`, `services/blob.py` | 가린 이미지 저장, Layout OCR, 페이지별 실패·재시도 |
| 계획 | `routers/plans.py`, `services/vision.py`, `services/plan_builder.py` | 여러 문서의 OCR + 이미지로 Vision 해석, `VisitPlan` 생성 |
| 검증 | `services/evidence_validation.py`, `instruction_validation.py`, `event_validation.py` | 원문 대조, 날짜·시각 형식, 선택 표시, 생활 안내 분리 |
| 요청 상태 | `routers/operations.py`, `services/operations.py` | claim·lease·상태 기록, 결과 재사용, 30일 논리 만료 |
| 음성 | `routers/speech.py`, `services/speech*.py` | TTS(mp3), STT(Azure 또는 faster-whisper) |

기술: Python 3.11, FastAPI, Pydantic, Azure SDK.

### 3.3 외부 서비스

| 서비스 | 용도 | 설정(환경 변수) |
| --- | --- | --- |
| Azure Blob Storage | 가린 이미지·OCR·결과·상태 기록 | `BLOB_CONNECTION_STRING` |
| Azure AI Document Intelligence | Layout OCR | `DI_ENDPOINT`, `DI_KEY` |
| Azure OpenAI | 이미지+OCR 해석 | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_KEY`, `AZURE_OPENAI_DEPLOYMENT` |
| Azure AI Speech | TTS·STT | 서버 음성 설정 |
| 카카오톡 | 일정 공유 수신 | 없음(앱이 OS 공유 창으로 텍스트만 넘김) |

## 4. 주요 흐름

### 4.1 안내문 등록

```mermaid
sequenceDiagram
    actor U as 사용자
    participant A as 앱
    participant S as 서버
    participant B as Blob
    participant D as Document Intelligence
    participant V as Azure OpenAI

    U->>A: 촬영 · 같은 안내문 묶기
    A->>A: 기기 OCR·바코드로 개인정보 탐지 → 사용자 확인 → 가림
    loop 안내문마다
        A->>S: POST /api/documents (가린 이미지)
        S->>B: 이미지 저장
        S->>D: Layout OCR
        S-->>A: document_id, 페이지별 OCR·실패 상태
    end
    A->>A: 가린 사진을 기기에 30일 보관
    A->>S: POST /api/plans (document_ids)
    S->>V: 이미지 + OCR 해석 (동시 2개, 전체 75초)
    S->>S: 원문 대조·형식 검증 → VisitPlan
    S->>B: 결과 저장
    S-->>A: VisitPlan
    A->>U: 등록 전 확인 → 일정 저장(기기)
```

- 연결이 끊기면 앱은 `request-recovery.json`에 남긴 요청 정보로 같은 POST를 다시 보내거나 `GET /api/operations/{id}`로 상태를 확인한다. 서버는 완료 결과를 재사용하므로 AI를 다시 호출하지 않는다.
- 일부 장만 실패하면 실패한 장만 다시 보낸다. 끝내 읽지 못한 장이 있으면 `completeness = missing_pages`로 표시한다.

### 4.2 일정 사용

- 일정·체크·수정값은 기기 파일에만 저장한다. 서버 결과는 `plans.json`에 사본을 두어 서버 만료 뒤에도 일정과 원문 문장을 볼 수 있다.
- 알림은 기기 로컬 알림으로 예약하고, 일정을 고치면 다시 예약한다. 달력 등록은 OS 달력 앱에 사본을 만든다.
- 공유는 앱이 문구를 만들어 OS 공유 창에 넘기고, 사용자가 카카오톡에서 대화방을 고른다.

## 5. 배포와 환경

| 환경 | 구성 | 비고 |
| --- | --- | --- |
| 로컬 서버 | `uvicorn server.main:app --reload` | 환경 변수는 프로세스 환경에서 읽음(`.env` 자동 로드 없음) |
| 운영 서버 | App Service `hospitalchaebi-api`(리소스 그룹 `smu-team4`) | 시작 명령 `python -m uvicorn server.main:app --host 0.0.0.0 --port 8000` |
| 앱 개발 빌드 | `expo run:ios --device`, expo-dev-client | iOS는 개인 번들 ID로 로컬 서명 |
| 앱 목 모드 | `EXPO_PUBLIC_USE_MOCK=true` | 서버 없이 예시 결과로 화면 개발 |

CI/CD:

- `offline-server-ci.yml`: PR에서 비밀정보 없이 Python 3.11 오프라인 검사
- `deploy-api.yml`: `main`의 서버 관련 변경 push 시 테스트 → 런타임 파일만 ZIP → 압축 해제 검증 → OIDC로 Azure 로그인 → 배포. 앱 코드는 배포하지 않는다
- 앱은 아직 스토어·TestFlight 배포 파이프라인이 없다

## 6. 아키텍처 결정 기록

| ID | 결정 | 이유 | 결과·대안 |
| --- | --- | --- | --- |
| ADR-001 | 개인정보는 기기에서 가리고 가린 이미지만 보낸다 | 의료 문서 원본을 서버로 보내지 않기 위해 | 기기 OCR 정확도에 의존하므로 사용자 확인·수동 가림을 둠 |
| ADR-002 | 로그인 없이 기기에 저장한다 | 계정 관리 없이 시연 범위를 줄이고 서버에 사용자 데이터를 두지 않기 위해 | 휴대폰을 바꾸면 일정이 옮겨지지 않음. 결과 접근 제한을 위한 ‘기기 토큰’은 설계 예정 |
| ADR-003 | 서버 DB 없이 Blob에 JSON으로 저장한다 | 조회가 ID 단건뿐이고 장기 보관을 하지 않기 위해 | 검색·집계 불가. DB 도입 여부는 미확정 |
| ADR-004 | Layout OCR + Azure OpenAI Vision 조합 | 표·손글씨·체크 표시를 이미지와 함께 해석하기 위해 | 결과를 원문으로 검증. Custom Neural 모델은 별도 검토 |
| ADR-005 | 요청 상태 기록(claim·lease)과 결과 재사용 | 네트워크 끊김·재시도로 생기는 중복 과금 방지 | `uncertain` 상태는 운영자 확인 필요 |
| ADR-006 | 카카오 SDK 대신 OS 공유 창으로 공유 (2026-11-28) | 버튼 없는 긴 문구(준비사항 포함)를 보내고, 앱 키·콘솔 설정을 없애기 위해 | 공유 창에서 카카오톡을 고르는 단계가 하나 늘어남 |

## 7. 비기능 요구사항 대응

| 요구사항 | 설계 대응 | 상태 |
| --- | --- | --- |
| NFR-001 고령층 접근성 | `DESIGN.md` 기준 글자 18/20px, 터치 48×48, 버튼 56, 대비 4.5:1 | 구현. 화면별 수용 검증 미실행 |
| NFR-002 개인정보 최소 수집 | 기기 내 가림, 키는 서버 환경 변수, 로그에 이미지·OCR 원문 기록 안 함, 서버에 사용자 계정 없음 | 구현 |
| NFR-003 처리 상태 안내 | 요청 상태별 오류 코드와 `retryable`, 앱의 오류별 다음 행동 | 구현 |
| 보안 | `/api/*`에 공유 키(`X-API-Key`), CORS는 지정 origin만 | 공유 키가 앱 번들에 포함됨. 실서비스 전 인증·권한 분리 필요 |
| 비용 | 결과 재사용, Vision 동시 2개·SDK 재시도 0, 요청 예산 75초 | 다중 인스턴스 전체 한도는 미설계 |

## 8. 미결 사항

- 서버 DB 사용 여부, Blob 실제 삭제(수명 주기 규칙) 적용
- 결과를 올린 기기만 조회하게 하는 기기 토큰(11/29 설계 예정)
- Azure OpenAI 입력 데이터 보관 정책을 학생 구독에서 끌 수 있는지
- 음성 질문(`/api/ask`)과 앱 연결, Custom Neural 모델 적용
