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

### 3.4 문서 분석 모듈 분담 (2026-12-02)

`feature/ocr` 통합본 기준. 11/28 설계에서 변경된 문서 분석 구조는 아래와 같다.

| 처리 | 현재 담당 | 판단 범위 |
| --- | --- | --- |
| 개인정보 탐지·가림 | 기기 OCR·바코드 인식·가림 코드 | 가리기 전 파일은 기기 안에서 처리 |
| 글자·문단·표·좌표 | Document Intelligence Layout | 원문과 위치 제공. 선택표시의 의미까지 확정하지 않음 |
| 원문 구조 연결 | `EvidenceStructure` | 같은 이미지의 줄·표 칸·열 제목·행 연결. 전체 인용 범위가 같은 근거만 호환 |
| 문서 의미·선택·수정 흔적 | Azure OpenAI 멀티모달 모델 | 예약과 설명 구분, 본문·조건·대상 분리, 체크·강조·목록 기호 해석 |
| 판독 재확인 | DI Read 크롭 재판독, 이미지 전용 재판독 | 불확실한 인쇄 글자·추출 시 판독 불일치가 있는 줄 확인. 일치·불일치·불명확 결과를 보존하며 원문을 덮어쓰지 않음 |
| 검증·계획 조립 | 원문·시각·선택·연결 검증 코드 | 존재하는 근거, 날짜·시각, 조건·부정어 보존, 참조 대상 확인 |
| 문서 간·기존 일정 연결 | 후보 추리기 + AI 비교 + 연결 검증 | 관련 후보 안에서 적용 대상을 제안하고 모호한 연결은 확인 대상으로 유지 |

**날짜·시각 문맥:** 날짜 문맥 검사에서 `화요일`과 `(화)`를 동일하게 검증하고 실제 날짜의 요일과 대조한다. Vision이 목록 기호로 판정하고 원문에 연결한 표시를 날짜·시각의 문맥 검사에서도 재사용한다. 선택지·모호한 표시·다른 줄의 표시는 제거하지 않는다. 원문, 날짜·시각 값, 적용 조건, 공개 JSON 규격은 바꾸지 않는다.

**원문 구조 연결**

- `EvidenceStructure`에서 OCR 줄과 표 칸의 포함 관계·열 제목·행을 계산한다. 모델 입력, 표 안내 복원, 선택·문맥 검증이 같은 관계를 사용한다.
- 같은 이미지·위치에서 글자가 완전히 일치하는 줄/칸, 또는 칸 전체를 빠짐없이 구성하는 여러 줄만 같은 인용 범위로 인정한다. 일부 조건이 빠진 줄, 다른 행·이미지, 중복되어 위치가 모호한 칸은 합치지 않는다. 원문 ID·글자·좌표는 유지한다.
- Vision이 목록 번호로 확인한 표의 순서 표시는 해당 행을 찾는 데만 쓴다. 검사 선택의 근거로 사용하지 않는다.
- 별도 줄로 인식된 기호는 이미지 판정과 본문 연결이 유효할 때만 본문 대조에서 분리한다. 미선택·모호한 선택, 숫자·수학 기호·순서 표시는 이 처리로 확정하지 않는다.
- 모델에 포함 칸·열 제목을 전달하고, 일반 구역 제목과 실제 대상·조건을 구분하도록 지시한다. 공개 JSON·API·앱 타입은 유지한다.

**이미지 재판독과 대상 근거**

- `visual_reading`은 이미지 영역만 받아 전사한다. OCR 답안을 전달하지 않는다. 줄 양옆 여백을 포함하되 인접 열을 넘지 않게 자른다. 문서당 최대 8줄·1회·12초, 전체 요청의 남은 시간 안에서 실행한다.
- 재판독 대상은 실제 필드·안내에 영향을 주는 낮은 점수의 글자와 모델이 판독 불일치로 남긴 본문이다. 금식·복약 수량과 작은 장소 글자는 OCR 점수와 무관하게 우선 검토한다. 로고·항목 이름·미선택 문구까지 재귀적으로 수집하지 않는다. 표 칸 인용은 같은 원문 범위의 줄에 연결하며, 선명한 동일 근거가 따로 있으면 중복 재판독을 생략한다.
- 중앙 대상 줄과 주변의 다른 줄 조각을 구분해 전사한다. 주변 글자가 잘렸다는 이유만으로 대상 줄을 불명확하게 처리하지 않는다. 대상 자체가 흐리거나 잘렸으면 확인 상태를 유지한다.
- `reading_observation`에 원문 ID·페이지·좌표·원문·전사·판독 상태를 보관한다. 원문과 일치하는 선명한 전사만 판독 점수 경고 해소에 사용한다. 다른 전사는 원문을 교체하지 않으며, 인용한 부분에 영향을 주는 차이만 판독 충돌로 기록한다.
- 모델이 필드의 근거 ID를 빠뜨렸다면 해당 일정의 `basis_evidence_ids` 안에서 원문 구절 전체가 한 위치에 일치하는 경우만 복원한다. 검사명·진료과·장소에 적용하며 날짜·시각·필드 값·확인 상태는 바꾸지 않는다.
- 인쇄 예약의 검사명을 이미지에서 선명하게 다시 읽었고 같은 예약의 원문 위치가 입증되면, 명시적으로 분리된 안내 본문의 대상 근거로 사용할 수 있다. 검사명 자체의 확인 표시는 유지한다. 원래 연결된 일정만 검증하며, 이 판독값으로 다른 일정을 새로 고르지 않는다. 이미지·선택 판정이 없거나 모호함·후보 충돌이 있으면 적용하지 않는다.
- 예약일·시각의 원문 위치와 값의 확정 여부를 분리한다. 같은 예약의 날짜·시각 칸만 완전히 인용한 근거라면 연도·오전/오후가 미정이어도 안내의 대상 근거로 사용할 수 있다. 날짜·시각 확인은 유지하며 조건·기간·운영시간·선택지·충돌이 섞인 줄은 제외한다.
- 캐시와 평가 기록에서 같은 재판독 정보를 복원한다. 원문·페이지·좌표가 달라진 기록은 무효다. 시간 초과·연결 실패·거부·응답 잘림은 상태만 기록하고 원래 결과와 확인 요청을 유지한다. 자동 재호출은 하지 않는다.

**후속 검토 — 미구현**

1. 원문 단위 연결을 문단·문장 내 인용 범위까지 확장할지 검토한다. 현재 구현은 OCR 줄과 표 칸 범위다.
2. 모델이 본문을 다시 작성하는 대신 원문 범위와 관계를 반환하는 방식을 비교한다. 조건·부정어·순서의 누락과 잘못된 자동 확정도 함께 측정한다.
3. 보존한 불일치 전사를 사용자에게 수정 후보로 제시할지 검토한다. 현재 공개 응답에는 추가하지 않으며, 특히 숫자·금식·복약 안내를 자동 수정하지 않는다.
4. 여러 줄에 걸친 검사명과 본문·조건이 섞인 인용 범위는 추가 검증이 필요하다. 이번 대상 근거 보완은 한 줄의 전체 원문과 선명한 전사가 일치하는 경우로 제한한다. 같은 줄 전체를 담은 표 칸은 공통 근거 구조를 통해 연결한다.

| 후보 | 현재 결정 | 다음 채택 조건 |
| --- | --- | --- |
| 별도 Azure Vision OCR | 추가하지 않음 | 문서용 DI 대비 실제 판독 개선 근거가 있을 때 |
| Custom Neural | 준비 상태 유지, 이번 학습 없음 | 반복 양식의 필드 추출이 주요 오류일 때. 손글씨 OCR 엔진 자체 학습과 구분 |
| Content Understanding | 평가 도구로 유지 | 동일 문서에서 누락·잘못된 확정·불필요한 확인·비용이 개선될 때 |
| 불확실한 검사명을 이용한 근거 보완 | 동일 예약의 원문 위치가 입증된 경우만 적용 | 검사명 확인은 유지. 본문·조건·기존 연결이 보존되는지 검증. 다른 일정 자동 선택으로 확대하지 않음 |

DI Layout은 글자·표·선택표시·문서 구조를 제공한다([Layout 문서](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/prebuilt/layout?view=doc-intel-4.0.0)). Microsoft는 문서 OCR에 Document Intelligence를 안내하며, Read는 Layout의 기반 OCR이다([OCR 제품 구분](https://learn.microsoft.com/en-us/azure/ai-services/computer-vision/overview-ocr), [언어·모델 지원](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/language-support/ocr?view=doc-intel-4.0.0)). 같은 계열의 재판독 결과가 일치한다는 사실만으로 독립적인 정답 검증이 되지는 않는다.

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
