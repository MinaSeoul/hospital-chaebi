# 보관 만료 정기 작업 연결 (2026-12-05)

Azure Function 생성·코드 배포와 Timer 등록 확인 완료. 실제 삭제는 꺼져 있다. 사용자는 기존 두 Lifecycle 규칙의 비활성화를 알렸다. 운영 삭제를 켜기 전에 이번 API 서버 코드도 먼저 배포해야 한다. 날짜 수정 API는 여전히 별도 미구현이다. 커밋·병합은 사용자가 GitHub Desktop에서 직접 진행하며 에이전트는 실행하지 않는다.

## 현재 적용 상태

| 항목 | 확인 결과 |
| --- | --- |
| 대상 | `smu-team4` / `hospitalchaebi-retention`, Korea Central |
| 런타임 | Python 3.11 / Linux / Flex Consumption |
| 함수 | `cleanup_expired_payloads`, Timer, 사용 상태를 포털과 CLI에서 확인 |
| 실행 주기 | `0 0 18 * * *`: 한국 시각 매일 03:00, 월 약 30회 |
| 실제 삭제 | `RETENTION_CLEANUP_APPLY=false` |
| 정리 한도 | 1회 삭제 후보 최대 1000개. 전체 목록·메타데이터 조회 수의 상한은 아님 |
| 원문 저장소 | 기존 API와 동일한 `smuteam4blob` 연결로 수정. 비밀값은 코드·문서에 기록하지 않음 |
| 함수 호스트 저장소 | 신규 `smuteam4b39b`, Korea Central, StorageV2 / Standard_LRS |
| Always Ready | 미설정(`null`), 상시 대기 인스턴스 없음 |
| 메모리·최대 인스턴스 | 2048 MB / 최대 100. 최대값은 실제 실행 수나 고정 과금 대수가 아님 |
| 초기 등록 | `PYTHON_ENABLE_INIT_INDEXING=1` 적용. API 스키마·Pydantic 의존성을 제거한 독립 패키지로 배포 |
| 모니터링 | 생성 UI에서 Application Insights 연결 불가. 그룹 내 기존 Insights 리소스도 없음. 지속적인 실행 로그 수집은 아직 별도 미구성 |

배포 ID: `3bc429c7-3486-4ac3-b831-5ff4ac2c8f67`. 소스 ZIP SHA-256: `b5c27bbef0899700da0f14e4e3a70ae2110d339df7e48f130906d3c2738df9b2`. 원격 빌드와 배포 성공 후 실제 함수 목록 1개를 확인했다. 최초 배포의 성공 응답만으로 기능 완료로 판단하지 않았다.

실제 저장소의 삭제 없는 검증 결과: `scanned=1072`, `candidates=31`, `deleted=0`, `protected=490`, `unknown=551`, `changed=0`을 Cloud Shell에서 확인했다. 후보 31개는 문서 수가 아니라 사진·OCR·분석 결과 등 payload 파일 수다. `unknown`은 저널·소유권 등 허용 목록 밖의 보존 메타데이터를 포함한다. 검증은 실제 Timer 예약 실행이 아닌 동일 패키지의 명시적인 `apply=False` 직접 호출이다. 운영 데이터의 실제 삭제는 수행하지 않았다. 마지막 설정 조회에서 `RETENTION_CLEANUP_APPLY=false`, `RETENTION_SCHEDULE=0 0 18 * * *`를 확인했다.

## 1. Azure 포털에서 Function App 생성

Azure 상단 검색 → ‘함수 앱 / Function App’ → 만들기. **기존 OCR 서버 App Service와 별도로 생성**한다.

| 항목 | 값 |
| --- | --- |
| 구독·리소스 그룹 | 기존 병원채비 프로젝트와 동일한 항목 |
| 이름 | 예: `hospitalchaebi-retention` (전역 중복이면 변경) |
| 호스팅 | Flex Consumption |
| 런타임 | Python 3.11, Linux |
| 지역 | 기존 리소스와 같은 지역이 지원되면 선택, 아니면 프로젝트에서 사용 가능한 지원 지역 |
| 모니터링 | 지원되면 Application Insights 사용. 이번 생성 UI에서는 선택 불가여서 미연결 |
| Storage | Function 실행에 필요한 저장소를 생성 화면에서 지정. 환자 데이터 저장소와 별개일 수 있음 |

‘검토 + 만들기’에서 생성 리소스와 비용 표시를 확인하고 생성한다. 이 단계만으로 코드가 배포되거나 데이터가 삭제되지는 않는다. [공식 Flex 생성 안내](https://learn.microsoft.com/en-us/azure/azure-functions/flex-consumption-how-to).

## 2. 새 Function App의 환경 변수

새 함수 앱 → Settings → Environment variables → App settings에서 아래 값을 추가하고 저장한다. 기존 App Service가 아닌 **새 Function App**의 설정이다.

| 이름 | 최초 값 |
| --- | --- |
| `BLOB_CONNECTION_STRING` | 기존 병원채비 API App Service가 사용하는 **smuteam4blob 연결 문자열**과 같은 값. 채팅·스크린샷·Git에 노출하지 않음 |
| `RETENTION_SCHEDULE` | `0 0 18 * * *` (한국 시각 매일 03:00, 삭제 없이 확인) |
| `RETENTION_CLEANUP_APPLY` | `false` |
| `RETENTION_CLEANUP_LIMIT` | `1000` |
| `PYTHON_ENABLE_INIT_INDEXING` | `1` (현재 배포에 적용한 초기 함수 등록 설정) |

`AzureWebJobsStorage` 등 생성 시 설정된 호스트용 값은 임의로 바꾸지 않는다. 호스트용 저장소와 정리 대상 저장소 연결은 역할이 다르다. AI API 키·기기 토큰은 이 작업에 필요하지 않다. Timer는 스케줄 모니터링을 사용하고 시작 시 강제 실행은 하지 않는다.

## 3. 코드 배포

저장소 루트에서 패키지를 다시 만들 수 있다.

```powershell
.venv/Scripts/python.exe tools/azure/package_retention_function.py
```

결과는 `data/build/retention-function.zip`이다. ZIP은 7개 파일, 4474바이트의 소스 패키지이며 `chaebi_retention` 독립 패키지와 Function 코드·의존성 목록만 포함한다. API의 Pydantic 스키마·AI 모듈은 포함하지 않고 Blob SDK도 실행 시 로드한다. 환경 변수·사진·OCR 결과·기기 토큰은 포함하지 않는다. Azure 원격 빌드가 런타임에 맞는 의존성을 설치한다.

Azure CLI에 로그인되어 있고 올바른 구독이 선택된 터미널에서, 실제 리소스 그룹·새 Function App 이름으로 치환해 실행한다. 이 명령은 해당 Function App 코드를 배포하므로 **OCR API나 다른 함수 앱을 대상으로 지정하지 않는다.** Python 의존성은 Linux 원격 빌드로 설치한다.

```powershell
az functionapp deployment source config-zip --resource-group <리소스그룹> --name <새FunctionApp이름> --src data/build/retention-function.zip --build-remote true
```

참고: [공식 Flex 배포](https://learn.microsoft.com/en-us/azure/azure-functions/flex-consumption-how-to), [Python 원격 빌드](https://learn.microsoft.com/en-us/azure/azure-functions/python-build-options).

## 4. 삭제 없는 최초 검증

함수 목록의 `cleanup_expired_payloads`를 확인한다. Insights가 미연결이므로 이번에는 Cloud Shell에서 동일한 배포 코드의 `sweep(..., apply=False)`로 실제 저장소 접근·집계만 검사하며 사진·원문·연결값을 출력하지 않는다. 이 검사는 Azure Timer의 예약 실행·실제 삭제 수용을 대신하지 않는다. 명시적인 삭제 수용 검사는 별도 테스트 환경의 가상 자료로 수행한다.

- `candidates`: 이번 실행에서 만료 대상으로 판단한 수. 실제 삭제 수는 아님.
- `protected`: 미래 기한 또는 미발행 계획에서 참조하는 원문으로 보존한 수.
- `unknown`: 삭제 허용 목록 밖의 경로·메타데이터 또는 명확한 기한이 없어 보존한 수. 메타데이터도 이 수에 포함되므로 모두 오류라는 의미는 아님.
- `changed`: 실행 중 기한·ETag가 달라졌거나 안전하게 삭제할 수 없어 건너뛴 수.
- `limited`: 한도 이후 이번에 처리하지 않은 수.

명확한 만료 인덱스가 없는 구형 사진·체크포인트 등은 임의로 삭제하지 않는다. 소프트 삭제 사본·이전 버전·스냅샷도 이 코드가 영구 삭제하지 않는다. 스냅샷 때문에 현재 Blob 삭제가 거절되면 설정 검토가 필요하다. 전 컨테이너의 메타데이터를 읽는 초기 소규모 프로젝트용 작업이므로 실행 시간·요청량을 확인한다.

## 5. 운영 전환은 검증 후

1. 최신 API 서버도 배포한다. 이 버전은 삭제 fence를 확인해 삭제 중인 원문을 새 계획에 연결하지 않는다. **서버가 구버전인 상태에서 실제 삭제를 켜지 않는다.**
2. 기존 Lifecycle 두 규칙이 비활성 상태로 반영되었는지 확인한다. 기존 실행 중 작업은 중단 반영에 최대 24시간이 걸릴 수 있다.
3. 신규 앱과 서버의 보관 정책을 가상 자료로 검증한 후 API App Service에서 `EVENT_RETENTION_ENABLED=true`로 전환한다. 구형 결과는 자동 재분석·연장되지 않는다.
4. 정리 대상을 검토하고 실제 삭제 검증이 끝난 뒤 Function App에서 `RETENTION_CLEANUP_APPLY=true`로 바꾼다.
5. `RETENTION_SCHEDULE=0 0 18 * * *`로 바꾸면 매일 UTC 18:00, 한국 시각 다음 날 03:00에 실행한다. 조회는 만료 시각부터 막히며 실제 정리는 다음 실행 시점에 이루어진다. 실패하면 다음 실행까지 더 늦어진다.

이 작업은 별도 서버 프로세스의 정기 실행이며 Codex 알림 자동화가 아니다. [Timer 공식 문서](https://learn.microsoft.com/en-us/azure/azure-functions/functions-bindings-timer?pivots=programming-language-python).

## 비용 점검의 범위

- 5분마다(월 약 8640회)에서 하루 1회(월 약 30회)로 낮췄다. 함수는 AI를 호출하지 않으며 Always Ready도 켜지 않았다.
- Flex 온디맨드의 무료 할당은 구독 단위로 적용되는 조건부 혜택이다. 이 교육용 구독의 적용 여부·잔여 할당은 확인하지 못했다. 무료 할당만으로 총 비용 0원을 보장하지 않는다. [공식 요금](https://azure.microsoft.com/en-us/pricing/details/functions/).
- 새 호스트 저장소·코드 패키지 용량, Blob 목록/읽기 요청, 소프트 삭제 사본 등의 저장 비용은 별도다. 정리 한도 1000은 조회 요청 수를 1000으로 제한하는 설정이 아니다.
- 월 실제 비용 API 조회는 429 요청 제한으로 실패했다. 구독의 Defender for Storage 요금 설정 조회는 현재 계정의 권한 부족(403)으로 실패했다. 이 두 항목을 ‘무료/비활성 확인’으로 기록하지 않는다. 보안 설정을 임의로 끄거나 권한을 추가하지 않았다.
