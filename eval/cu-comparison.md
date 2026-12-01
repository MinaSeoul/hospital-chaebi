# Content Understanding 비교

DEV 문서로 현재 Layout·Vision 처리와 Content Understanding을 비교한다. 앱과 서버의 분석 경로는 바꾸지 않는다.

## 처리 구조

```text
가림 이미지 → CU 추출 규격 → 원문·좌표 연결 → 기존 공통 검증 → VisitPlan
가림 이미지 → Layout·Vision ──────────────→ 기존 공통 검증 → VisitPlan
```

- `cu_schema.py`: 예약, 시각, 선택표시, 안내 본문, 적용 조건, 대상 일정을 분리한다. CU 필드에는 값 자체를 받고 앱의 상태·근거 객체는 변환기에서 만든다.
- `cu_adapter.py`: CU markdown 범위와 페이지 좌표로 근거를 구성한다. 본문·조건·문맥의 인용 범위를 구분하며 생성한 설명은 진단 기록에만 남긴다. 안내 문장은 실제 인용 원문으로 구성한다.
- `run_cu_comparison.py`: 이미지·모델·규격 해시로 실행과 재사용을 관리한다. 변경된 규격은 별도 출력 폴더를 사용한다.
- `summarize_cu_comparison.py`: 저장 결과를 다시 변환하고 같은 `build_plan()` 검증에 넣는다. 변환기 수정만 확인할 때는 Azure를 다시 호출하지 않는다.

내용 검증과 일정 연결 규칙은 실험 때문에 완화하지 않는다. CU가 반환한 점수를 근거 일치나 의료 안내의 정확도로 간주하지 않는다.

## 설정

`data/cu-comparison/.env`:

```dotenv
CU_ENDPOINT=https://<resource>.services.ai.azure.com/
CU_KEY=
CU_API_VERSION=2025-11-01
CU_COMPLETION_MODEL=gpt-5
CU_COMPLETION_DEPLOYMENT=<deployment>
CU_EMBEDDING_MODEL=text-embedding-3-large
CU_EMBEDDING_DEPLOYMENT=<deployment>
```

CU 리소스의 기본 모델 연결이 위 배포와 일치해야 한다. 현재 방식은 기존 `server/.env`를 사용한다. 키와 결과는 Git에서 제외된 `data/`에 둔다.

선정 목록 `data/cu-comparison/selection.json`의 `documents[]`에는 `doc_id`, `usage: "dev"`, `pilot`, `image_path`, `image_sha256`이 필요하다. 원본 묶음과 DEV/TEST 구분은 팀 평가 목록을 따른다.

## 실행

저장소 루트, 기존 Python 가상환경에서 실행한다.

```bash
# 호출 없이 대상과 이미지 해시 확인
python eval/run_cu_comparison.py --provider cu

# 실제 호출: 같은 DEV 문서, 한 번에 최대 5장
python eval/run_cu_comparison.py --provider current --execute
python eval/run_cu_comparison.py --provider cu --out data/cu-comparison/pilot-native --execute

# 저장 결과 변환·검증·사용량 집계. 외부 호출 없음
python eval/summarize_cu_comparison.py

python -m unittest eval.test_cu_comparison
```

`--ids DUM_0001 DUM_0014`로 일부만 선택할 수 있다. `--execute`가 있어야 과금되는 분석 요청을 보낸다. 완료된 입력·설정은 재사용한다. 요청 접수 여부가 불명확하면 자동 재전송하지 않는다. `operation.json`과 `started.json`을 지워 재호출하기 전에 Azure 작업 상태를 확인한다.

기존 기준 결과를 재사용하는 경우:

```bash
python eval/summarize_cu_comparison.py --current data/cu-comparison/revision-2/current --current-fallback data/cu-comparison/pilot/current --cu data/cu-comparison/revision-2/cu --setup data/cu-comparison/revision-1/cu --target-documents 13 --out data/cu-comparison/revision-2/summary.json
```

## 결과

| 파일 | 내용 |
| --- | --- |
| `result.json` | 원 응답, 입력 해시, 모델·규격, 시간·사용량 |
| `adapted.json` | CU 결과를 기존 검증 입력으로 변환 |
| `grounding.json` | CU 원문 범위·좌표·점수 |
| `B0.json` | 검증 전 결과 |
| `B.json` | 현재 공통 검증을 적용한 결과 |
| `data/cu-comparison/summary.json` | 문서별 결과와 사용량·비용 추정 |

## 비교 범위

- CU 변환기는 단일 페이지, `codePoint` 오프셋만 지원한다. 근거는 CU markdown의 실제 범위와 페이지 좌표에서 만든다. 생성된 문장을 원문 근거로 대신하지 않는다.
- 원문과 추출값에 같은 연월일이 명시된 경우에만 날짜 표시 형식을 정규화한다. 날짜 숫자 사이의 실제 구분자를 보존한다. 누락된 연도는 채우지 않는다.
- 시각 추출이 비었을 때 같은 예약일시 셀 또는 예약일시가 명시된 문단에 날짜와 시각이 하나씩 있는 경우만 복원한다. 운영시간, 예상 시각, 범위, 오전·오후가 모호한 값, 모델이 불확실하다고 표시한 값은 확정하지 않는다.
- 안내 본문의 인용이 문장 일부에 그치면 해당 CU 문단의 원문까지 보존한다. 이때 인접 행동이 함께 들어오거나 중복 안내가 생길 수 있어 원본 대조가 필요하다. 생성 문장을 원문으로 간주하는 것과 안내 누락은 별도로 검사한다.
- CU 점수는 별도로 보관한다. DI 커스텀 모델 점수나 OCR 글자 점수로 간주하지 않는다. CU 점수의 판정 기준은 아직 검증하지 않았다.
- 현재 방식과 CU의 모델·프롬프트·근거 단위가 다르다. 경고 건수는 품질 점수가 아니다. 선택표시, 조건 보존, 필드 누락, 잘못 확정한 값을 원본과 함께 검토한다.
- 비용은 Global Standard 공개 단가로 추정한다. 현재 방식은 캐시 할인을 제외하고 DI S0를 가정한다. CU는 캐시 집계 해석에 따른 범위를 기록하고, 상단 추정에는 보고된 입력과 캐시 입력을 모두 일반 입력 단가로 계산한다. 학교 계약 할인·무료 할당량·세금·환율 및 실제 청구액과 다를 수 있다.
- 단가는 2026-12-01 Azure Retail Prices API 조회 기준이다. `--target-documents`의 목표 장수와 완료 장수로 남은 호출 비용을 추정한다. 재사용한 결과의 비용도 비교 총액에 들어가므로 이번 실행에서 추가로 발생한 비용과 구분해야 한다.

설정 오류가 있던 초기 CU 호출은 `pilot/cu/`에 남겨 최종 비교와 분리하며 비용에는 포함한다. 전체 실행 전 모델과 규격을 고정한다.

## DEV 검증 기록

2026-12-01 규격 2의 13장 결과와 원본 대조 기록은 `data/cu-comparison/revision-2/`에 있다. `review.md`는 관찰 결과, `summary.json`은 사용량·시간·경고 집계다.

- 기존 방식의 5장 결과를 재사용하고 8장을 추가 호출했다. CU는 최종 규격으로 13장을 호출했다. 개발 중 별도 규격으로 호출한 2장은 비용에만 포함한다.
- 예약표, 문자, 날짜 없는 안내, 입원 안내, 손글씨·선택표시 문서를 포함했다. 마지막 3장은 규격과 변환기를 고정한 뒤 확인했다.
- 모두 DEV 자료다. 모델 가중치를 학습하지 않았으며 최종 TEST 자료는 규격 수정에 사용하지 않았다. 일부 DEV 검증 결과를 보고 변환기를 수정했으므로 13장 전체를 미사용 평가셋으로 보고하지 않는다.
- CU의 명확한 날짜·시각 복원은 확인했지만 안내 누락, 필드 역할 혼동, 문맥 인용 및 선택표시 문제가 남았다. 운영 경로 전환 기준을 충족하지 않았다.
- 다중 페이지·앱 화면·기존 일정과의 통합은 이번 비교 범위에 포함하지 않는다.
