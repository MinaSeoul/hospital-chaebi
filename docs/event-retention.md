# 일정일 기준 보관 전환 (2026-12-05)

상태: 최초 분석 시 기한 산정·기기 사진 반영(1~2단계)과 정리 코드를 구현했다. Azure Function 코드 배포·Timer 등록을 확인했고 하루 1회 dry-run으로 설정했다. 사용자가 기존 두 규칙을 ‘사용 안 함’으로 변경했다고 알렸다(별도 포털 재확인 없음). 이번 API 변경의 main 커밋·배포, 실제 삭제·실기기 검증은 아직 별도다. 날짜 수정 동기화(3단계), 다른 안내와의 연결에 따른 재산정도 후속 작업이다. [현재 Azure 설정·비용 확인 범위](retention-function-setup.md)를 따른다.

## 구현 규칙

- `EVENT_RETENTION_ENABLED=true`일 때 신규 VisitPlan에 선택 필드 `retention`을 저장·응답한다. 기본은 꺼짐이다. 기존 결과는 자동 재분석하거나 마이그레이션하지 않는다.
- `events[].fields.date`가 `status=extracted`, `needs_review=false`, 확인 사유 없음인 실제 ISO 날짜만 사용한다. 일정 종류와 무관하게 유효한 날짜를 사용하므로 진료·검사·수술 날짜가 구조화되어 있으면 적용한다. 수술 전용 추출 종류를 추가한 것은 아니다.
- 결과 안의 가장 늦은 일정일을 기준으로 그 다음 날부터 30일을 온전히 보관한다. 예: 2027-01-10 일정 → 2027-02-09까지 보관 → 2027-02-10 00:00 KST 만료(`2027-02-09T15:00:00+00:00`).
- 최소 기한은 결과 저장 시점 + 30일이다. 날짜 없음·확인 필요·잘못된 날짜·이미 지난 일정은 저장 후 30일로 대체한다.
- 대상은 기기의 가린 사진과 서버 사진·OCR·VisitPlan의 조회 기한이다. 기기의 일정·체크리스트·수정값 전체를 삭제하지 않는다.
- 날짜 없는 안내를 다른 결과의 일정에 연결하는 동작은 기기 전용이다. 그 연결로 서버 기한을 연장하는 것은 아직 구현하지 않았다.

```json
{
  "retention": {
    "policy": "event_date_30d_v1",
    "basis": "event_date",
    "anchor_date": "2027-01-10",
    "expires_at": "2027-02-09T15:00:00+00:00"
  }
}
```

`basis=registration`이면 `anchor_date=null`이다. 구형 응답은 필드를 생략한다. 기존 필드는 유지하는 선택 확장이다. 팀 간 공통 규격 확정과 버전 승인은 별도다.

## 저장·복구

- VisitPlan payload는 기존처럼 불변 저장한다. 생성 시 기한을 staged 결과·operation·result-index에도 적용한다. 저장 복구는 같은 기한을 재사용하며 AI를 다시 호출하지 않는다.
- 원문은 별도 만료 검사를 하므로 `uploads/retention/ocr/<document_id>.json`에 연장 기한을 저장한다. 사진·OCR 조회, OCR 요청 재사용과 상태 조회가 이 기한을 함께 따른다. 공유 원문은 ETag 조건부 쓰기로 가장 늦은 기한을 유지한다. 이 메타데이터는 payload보다 먼저 삭제하면 안 된다.
- 기존 원문 기한을 단축하거나 만료된 원문을 부활시키지 않는다. 이미 물리 삭제된 사진은 만료일 변경만으로 복구되지 않는다.
- 앱은 POST 응답 기한을 사진 인덱스에 기록한다. 결과 GET/기기 결과 로드에서도 기한을 반영한다. 구형 사진은 `savedAt + 30일`을 유지한다. 사진 정리는 기존처럼 앱에서 기록을 읽을 때 수행하며 정확한 시각의 백그라운드 파일 삭제를 보장하지 않는다.
- 복구 기록 자체는 기존 30일 제한을 유지한다. 복구 상태의 `expires_at`으로 사진 기한을 저장하며, 이후 결과 조회에서도 확인한다.

## Azure 작업 순서 (사용자 진행 포함)

1. 코드 배포와 앱 갱신이 필요하다. 먼저 `EVENT_RETENTION_ENABLED`는 `false` 또는 미설정으로 둔다.
2. 기존 규칙은 삭제하지 않고 ‘사용 안 함’으로 남긴다. 이 경우 별도 JSON 백업은 필수가 아니다. 이름은 `uploads-tagged-payload-31d`, `untagged-payload-paths-31d`다. [정책 파일](../tools/azure/blob-lifecycle-31d.json)도 비활성 상태로 맞췄다. 다른 규칙은 보존한다.
3. 새 정책의 사진·OCR·`results/plans/`·plan `staged-results/`가 먼저 지워지지 않도록 두 규칙을 비활성화하거나 적용 범위를 재설계한다. 변경 반영에는 지연이 있으므로 실행 중인 삭제도 확인한다. 정책 전체를 덮어쓰지 않는다.
4. 일정별 `expires_at`을 읽는 정기 삭제 작업을 `server/services/retention_cleanup.py`에 구현했다. Azure Timer 연결과 실제 저장소 검증은 남아 있다. 초기에는 `RETENTION_CLEANUP_APPLY=false`로 삭제 없이 대상 수만 확인한다. [Function 생성·설정·배포 안내](retention-function-setup.md)를 따른다. 두 규칙이 꺼져 있는 동안 실제 자동 정리는 중단된 상태다.
5. 정기 작업 설계: plan은 `results/result-index/plan/`, OCR/사진은 `uploads/result-index/ocr/`와 `uploads/retention/ocr/` 중 늦은 기한을 확인한다. 저장 중인 작업·staged plan의 원문 참조·공유 원문을 함께 확인하고 삭제 직전 기한을 재검증한다. `operations/`, `analysis-history/`, `result-index/`, `retention/`는 삭제 대상에서 제외한다. 체크포인트·Vision 캐시·구형 자료도 별도 정리해야 한다. 처음에는 삭제 없이 대상만 집계한다.
6. 준비 후 App Service → Settings → Environment variables → App settings에서 `EVENT_RETENTION_ENABLED=true`를 추가하고 Apply한다. 앱이 재시작된다. 다른 환경 변수는 변경하지 않는다.
7. 테스트 환경에서 먼 예약을 분석해 POST/GET 기한·원문 사진·operation 상태·재요청의 AI 중복 호출 방지를 확인한다. 만료 직전과 정각 410, 실제 정리와 보호 경로도 검증한다. 운영 데이터의 시간을 임의로 바꾸지 않는다.

Blob 소프트 삭제·이전 버전·스냅샷은 별도 보존 정책이다. 삭제 실행과 영구 삭제 완료를 구분한다. 기존 보존 기간을 임의로 줄이지 않는다.

근거: [Azure Lifecycle 조건](https://learn.microsoft.com/en-us/azure/storage/blobs/lifecycle-management-policy-structure), [실행 지연](https://learn.microsoft.com/en-us/azure/storage/blobs/lifecycle-management-overview), [App Service 환경 변수](https://learn.microsoft.com/en-us/azure/app-service/configure-common?tabs=portal).

## 다음 서버 작업: 날짜 수정 연동 (3단계, 미구현)

- 현재 `planStore.updateEvent()`는 기기 수정값과 로컬 알림만 갱신한다. 서버는 변경 날짜를 모른다.
- 기기 소유권을 확인하는 수정 API를 추가한다. 앱은 임의 만료일 대신 `plan_id`, `event_id`, 확인한 날짜와 변경 버전을 보내고 서버가 검증·계산한다.
- 불변 원문과 별도 수정/보관 메타데이터를 저장하고 원문·결과·복구 상태의 기한을 함께 갱신한다.
- 오프라인 수정의 재전송 큐·실패 표시·충돌 제어가 필요하다. 서버가 확정한 기한을 기기에 반영하고 만료·삭제 자료는 자동 복구하지 않는다.
- 연결·해제·삭제와 공유 원문은 참조별 기한 관리가 필요하다. 현재 최대 기한만 유지하는 메타데이터로 변경 후 정확한 단축 계산은 할 수 없다.

## 검증 기록 (2026-12-05)

- `.venv/Scripts/python.exe -m unittest server.tests.test_event_retention -v`: 8개 통과. 소켓 없이 실제 계획 생성 함수·계획 빌더·Blob 저장소·operation journal을 호출하고 AI/Blob 경계만 대체했다. KST 날짜 경계, 미확정 날짜 대체, 기본 꺼짐, 30일 이후 원문·재요청·상태, 410 경계, 저장 실패 후 기한 유지, 공유 원문의 CAS와 만료 자료 부활 방지를 확인했다.
- 앱 `npm run typecheck`, `npm test`: 타입 검사와 330개 테스트 통과. POST 기한 전달, 기기 사진 저장·재시작, GET 및 복구 상태의 기한 반영, 기존 사진 호환을 포함한다.
- 서버 전체 오프라인 검사: 963개 실행 중 191개 오류. 이 PC의 Python 3.12 Windows 이벤트 루프용 로컬 `socketpair()` 생성이 `WinError 10014`로 실패하여 HTTP TestClient 기반 검사 등을 완료하지 못했다. 샌드박스 밖에서도 동일했으며 외부 네트워크 시도는 0회였다. 전체 검사 통과로 기록하지 않는다.
- Azure 호출·실제 Blob 보존/삭제·배포·실기기 검증은 미실시다. 로컬 로그는 `data/event-retention/`에 보관한다(Git 제외).

후속 검증: 정리 작업 8개와 기존 보관 정책 8개, 합계 16개 직접 호출 테스트 통과(`data/event-retention/cleanup-tests.log`)를 경량 패키지 분리 후에도 확인했다. dry-run 무변경, 명시 기한·허용 경로만 삭제, 늦은 기한·미발행 계획 원문 보호, 불명확한 기한 보존, 삭제 직전 재확인·ETag, 정리 횟수 제한과 재실행, 삭제 fence를 통한 원문 부활 방지를 확인했다. 소스 ZIP은 최종 7개 항목으로 Python 컴파일을 확인했다. Azure SDK의 실제 삭제·소프트 삭제·스냅샷은 미검증이다.
