# 검증 규칙표 (틀 + 기존 코드 현황 초안)

- 담당: 평가 담당 (검증·최적화 레이어)
- 작성일: 2026-11-26 / 상태: **틀과 초안**. 규칙 번호는 임시입니다.
- 목적: ① 기존 서버 검증이 이미 하는 것과 ② 검증·최적화 레이어가 채울 빈 곳 후보를 한 표로 맞춰, 중복 구현을 피하고 레이어 규칙을 정한다.
- 근거: `main`의 `server/services/plan_builder.py`, `evidence_validation.py`, `vision.py`와 테스트 이름. **코드를 읽은 것이고 서버 테스트를 실행하지 않았다.** 함수 이름으로 가리키고 줄 번호는 적지 않는다.
- 11/28 `main` 기준 재확인 내용은 §1-B, §2-B에 있습니다. 규칙 번호는 임시입니다.

## 0. 읽는 법

| 용어 | 뜻 |
| --- | --- |
| 확정 | `needs_review`가 거짓이고 값이 있음 |
| 확인 필요 | `needs_review`가 참 (값이 있거나 `null`) |
| 보류 | 값 `null` + 확인 필요 |
| 집중 / 기본 | 의료 중요도(프로젝트 내 우선순위). 집중: 예약 일시, 금식, 복약. 기본: 검사명, 도착 시각, 장소, 준비물 등 |

## 1. 기존 서버 검증이 이미 하는 것 (코드를 읽은 범위)

| ID | 대상 | 검사 | 실패 시 | `review_reason` | 코드 위치 | 테스트(이름으로 짐작) |
| --- | --- | --- | --- | --- | --- | --- |
| R01 | 날짜 (집중) | 값이 실제 있는 `YYYY-MM-DD`인가 | 값 비움, 확인 필요 | `invalid_format` | `_check_field` | `test_invalid_date_is_cleared_and_flagged` |
| R02 | 모든 필드·시각 | 인용한 근거 ID가 실제 있는가 | 확인 필요 | `insufficient_evidence` | `_check_field`, `_check_time`, `_Checker.ids` | `test_unknown_evidence_ids_are_dropped`, `test_source_validation*` |
| R03 | 모든 필드·시각 | 모델이 인용한 원문(`raw_text`)이 근거 글에 있는가 | 확인 필요 | `insufficient_evidence` | `_Checker.contains` | `test_raw_text_not_in_cited_evidence_needs_review` |
| R04 | 진료과·검사명·장소·병원 (기본) | 값 글자가 근거 글에 있는가 | 확인 필요 | `insufficient_evidence` | `_check_field` | `test_value_not_in_cited_evidence_needs_review` |
| R05 | 날짜 (집중) | 인용 문구에 묶인 **같은 근거 안의 완전한 날짜**와 일치하는가. 연도 추정 금지, 연도 둘이면 모호 | 값 비움, 확인 필요 | `insufficient_evidence` | `_Checker.date_supported`, `dates_for_quote` | `test_missing_year_stays_null`, `test_invented_year_is_cleared`, `test_valid_but_different_date_is_cleared`, `test_partial_*` |
| R06 | 시각 (집중) | `HH:MM` 형식, 끝 시각이 시작보다 이른가 | 값 비움, 확인 필요 | `invalid_format` | `_hhmm`, `_check_time` | `test_invalid_time_is_cleared_and_flagged` |
| R07 | 시각 (집중) | 인용 문구에서 시각이 도출되는가. 상대 시간("30분 전")은 계산하지 않고, 오전·오후가 모호하면 둘 다 후보, 소요시간·대기시간 표기는 시각이 아님 | 값 비움, 확인 필요 | `insufficient_evidence` | `_Checker.temporal`, `times_in` | `test_valid_but_different_time_is_cleared`, `test_relative_*`, `test_colon_duration_*`, `test_ambiguous_day_period_*` |
| R08 | 시각 | 시작을 확정 못 하면 끝 시각도 확정하지 않음 | 끝 시각 비움 | - | `_check_time` | 이름으로 못 찾음 (본문 확인 필요) |
| R09 | 시각 종류 | `kind`가 허용값(`appointment`, `check_in`, `arrive_by`, `unknown`)인가. 허용 밖은 `unknown` | `unknown`으로 바꿈 | - | `_check_time` | `test_appointment_and_arrival_kinds_are_preserved` |
| R10 | 체크박스로 고른 값 | 선택 표시가 `selected`이고 점수가 기준 이상이며 **글자 근거도** 있는가. 미선택·점수 낮음은 근거가 안 됨 | 값 비움, 확인 필요 | `insufficient_evidence` | `_Checker.checkbox_supported` | `test_checkbox_choice_keeps_value_and_candidate`, `test_unselected_checkbox_*`, `test_selected_mark_alone_is_not_textual_evidence` |
| R11 | 후보 | 형식이 틀린 후보 값은 `null`, 없는 근거 ID는 삭제 | 후보 정리 | - | `_candidates` | `test_invalid_candidate_values_are_cleared`, `test_corrected_time_conflict_and_candidates_survive` |
| R12 | 값이 갈릴 때 | 정규화한 값이 둘 이상 다르면 확정하지 않고 후보 보존 | 값 `null`, 확인 필요 | `conflict`(또는 `ambiguous`) | `_resolve_candidates` | `test_corrected_time_is_not_confirmed_and_keeps_both_candidates`, `test_conflicting_dates_are_not_confirmed_even_if_model_marked_extracted`, `test_printed_only_candidates_are_not_returned` |
| R13 | 필드·시각 (OCR 점수) | 근거가 OCR 확인 필요 표시이거나, 같은 값의 커스텀 모델 점수가 기준 미만이거나, 값 안에 OCR이 자신 없는 글자가 있는가 | 확인 필요 | `insufficient_evidence` / `low_confidence` | `_score_check`, `_Checker.confidence`, `weak_text` | `test_low_custom_confidence_needs_review`, `test_low_confidence_ocr_word_inside_value_needs_review`, `test_low_confidence_ocr_word_in_label_is_ignored`, `test_confidence_comes_only_from_custom_model`, `test_partial_ocr_evidence_is_never_confirmed` |
| R14 | 준비사항 (금식·복약 집중) | 문장이 인용 근거와 같은 글인가. 제목어("준비물:" 등)만 뺄 수 있고 조건·부정어·숫자·단위는 바꿀 수 없음 | 확정 안 함 | `insufficient_evidence` | `instruction_supported`, `_Checker.exact_text` | `test_dropping_a_condition_or_negation_*`, `test_unrelated_instruction_*`, `test_multiline_instruction_*` 외 |
| R15 | 준비사항의 조건 | 조건이 근거와 본문 양쪽에 있는가 | 확정 안 함 | `insufficient_evidence` | `build_plan` 안 안내 처리부 | `test_invented_condition_is_not_confirmed` |
| R16 | 안내→일정 연결 | `applies_to`를 일정에 대응시키지 못하거나 일부만 되면 | 연결 비움, 확인 필요 | `unclear_event_link` | `build_plan` 안 안내 처리부 | `test_unknown_event_link_needs_review` |
| R17 | 문의처 | 번호 숫자가 근거에 있는가 | 확인 필요 | `insufficient_evidence` | `build_plan` 안 문의처 처리부 | `test_hallucinated_phone_number_needs_review` |
| R18 | 여러 문서의 병원 | 병원이 서로 다르거나 확인 불가면 합치지 않음 | 요청 거절(422) | - | `validate_hospital_merge` | `test_hospital_merge` |
| R19 | 이벤트 | 필드와 시각이 **모두 없는** 이벤트는 결과에서 뺌 | 이벤트 제거 | - | `build_plan` | 이름으로 못 찾음 (이벤트 제거 동작을 직접 시험하는 테스트가 없을 수 있음) |

### 코드를 다시 읽어 확인한 점 (11/26, 실행은 하지 않음)

| 항목 | 확인 결과 |
| --- | --- |
| R19 | `build_plan`에서 `if not fields and not times: continue`로 **필드와 시각이 모두 없는 이벤트는 제거**됨. 필드가 일부라도 있으면 남음. 제거된 일정은 채점에서 누락 일정으로 세어야 함 |
| R13 | (11/26 판단, **11/28 정정: 틀림**) `_score_check`는 필드·시각에서만 호출되지만, 준비사항 처리부도 `weak_text(..., require_all=True)`로 약한 글자를 검사하고 문의처도 `weak_text`를 씀. 11/26 당시 `main`이 달랐을 수 있으나 지금은 L04의 근거가 없음 → 아래 §1-B |
| R09 | `kind`는 허용값이 아니면 `unknown`으로 바꿀 뿐 내용(접수·도착·예약 표현)과의 대조는 없음 → L02의 근거 확인됨 |
| 테스트 이름 대조 | R08과 R19는 이름으로 직접 시험하는 테스트를 못 찾음. 본문을 읽지 않았으므로 "없다"가 아니라 "이름으로는 못 찾음" |

## 1-B. 11/28 `main` 기준 추가·정정 (OCR·추출 담당 #27 `feature/ocr` 병합 반영)

`origin/main` `017023e` 기준으로 `plan_builder.py`, `event_validation.py`, `evidence_validation.py`, `instruction_validation.py`와 테스트 이름을 다시 읽음. **실행은 하지 않음.**

| ID | 대상 | 검사 | 실패 시 | `review_reason` | 코드 위치 | 테스트(이름) |
| --- | --- | --- | --- | --- | --- | --- |
| R20 | 시각 범위 | `HH:MM~HH:MM`은 한 근거 안에서 양 끝이 일치하고 오름차순이며, 같은 오전·오후를 한 범위 안에서만 공유 | 시각 비움, 확인 필요 | `insufficient_evidence` | `time_range_supported`, `_check_time` | `test_time_ranges.py` (6개) |
| R21 | 시각 | 오전·오후가 없는 `7시 30분` 같은 값은 `allow_ambiguous=False`로 **확정하지 않음** (콜론 표기는 24시간으로 인정) | 확인 필요 | `insufficient_evidence` | `times_in`, `_check_time` | `test_unstated_period_or_date_boundary_is_not_resolved` |
| R22 | 시각 | "약·대략·예상·경·쯤·정도·전후"가 붙은 시각은 확정하지 않음 | 확인 필요 | `ambiguous` | `estimated_clock` | (이름으로 못 찾음) |
| R23 | 날짜 | "현재 진료일" 머리글이 진료 후 안내문에 있으면 예약이 아닌 맥락 날짜로 보고 일정을 만들지 않음 | 이벤트 제거 | - | `context_only_event`, `context_date_sources` | (이름으로 못 찾음) |
| R24 | 선택 검사 | 체크로 고른 검사는 선택 표시(`selected`, 점수 기준 이상)가 검사명 글자 **옆(bbox)** 에 있어야 함 | 모든 값 확인 필요 | `insufficient_evidence` | `selected_exam_supported` | `test_weak_selection_*` |
| R25 | 날짜 없음 | 일정에 날짜가 없으면 `date`를 `null` + 확인 필요로 채움 (빈 일정은 만들지 않음) | 확인 필요 | `incomplete` | `build_plan` | `test_missing_date_is_explicit_*`, `test_empty_event_is_not_created_*` |
| R26 | 준비사항·문의처 | 근거 안에 OCR이 자신 없는 글자가 있으면 확정하지 않음 (`weak_text`) | 확인 필요 | `low_confidence` | `build_plan` | `test_low_confidence_negation_and_contact_are_not_confirmed` |
| R27 | 경고 범위 | 경고 단어가 **값을 입증하는 줄** 밖이면(라벨·다른 필드) 다른 값을 오염시키지 않음 | (오탐 감소) | - | `weak_text` | `test_review_scope.py` |

## 2. 검증·최적화 레이어가 채울 빈 곳 후보 (가설, 아직 확정 아님)

> **11/28 재판정은 표 아래 §2-B에 있음.** 이 표의 "가설" 열은 11/26 기준이다.

각 행은 **코드에서 못 찾은 것**이거나 정리안이 요구한 것입니다. DEV에서 실제로 발생하는 빈도를 본 뒤 필요한 것만 구현합니다.

| ID | 대상 | 중요도 | 검사 | 입력 | 실패 시 (제안) | 이유 | 확인 방법 | 상태 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| L01 | 커스텀 모델 값과 Vision 값 | 날짜·예약 시각은 집중, 그 밖 기본 | 같은 필드를 두 경로가 **다르게** 뽑았는가. 지금은 같은 값일 때만 점수를 붙임(R13) | 입력의 `field_extraction`(커스텀 6필드), Vision 값 | 확인 필요 + 양쪽 값을 후보로 보존, 사유 `conflict` | 정리안 5-1: "OCR·Vision 결과 비교". 다수결이 안 되는 두 경로이므로 일치만 확정으로 | 합성 케이스로 시험. 커스텀 결과가 아직 없어 실제 빈도는 11/29 이후 | 가설 |
| L02 | 시각 종류 내용 | 기본, 예약 시각과 혼동되면 집중 | 시각 근거 글의 표현(접수·도착·예약)과 `kind`가 어긋나는가 | 시각의 `raw_text`, `kind` | 확인 필요, 사유 `ambiguous` | 평가시트 지표("접수를 예약으로 착각")와 노인에게 위험한 실수 | 표현 키워드 표를 만들어 합성·DEV 케이스로 시험. 오탐이 많으면 제외 | 가설 |
| L03 | 이벤트 일관성 | 집중 | 한 이벤트의 날짜·시각·검사명이 **같은 근거 영역**에서 왔는가 (같은 표 행·같은 블록·가까운 위치) | 근거 `bbox`·페이지·표 정보 | 섞임 의심이면 확인 필요, 사유 `unclear_event_link` 또는 `ambiguous` | 정리안: 항목이 따로 저장되어 잘못 매칭될 수 있음. 레이어가 필드를 따로 골라 합쳐 섞임을 만들지 않게 함 | 복수 일정 문서 DEV 케이스. 근거 위치가 없는 경우는 검사 불가로 표시 | 가설 |
| L04 | 금식·복약 숫자·단위 | 집중 | 숫자·시간·일수·단위가 OCR이 불확실하게 읽은 글자(`weak_text`)가 아닌가. R13이 준비사항에는 없어 보임 | 근거의 낮은 인식 글자, 준비사항 본문 | 확인 필요, 사유 `low_confidence` | 집중 항목에서 숫자 한 글자가 틀리면 위험 | R13 적용 범위를 코드로 확인 후 합성 케이스 | 가설 |
| L05 | 인접 줄의 조건·부정어 | 집중(금식·복약), 기본 | 모델이 인용한 줄 **옆 줄**에 조건("단", "~인 경우", "제외", "금지", "가능")이 있는데 문장에 없는가. R14는 인용 근거와의 일치만 봄 | 같은 블록의 인접 근거 | 확인 필요, 사유 `insufficient_evidence` | 근거는 맞지만 조건을 놓친 경우를 R14가 못 잡을 수 있음 | 합성 케이스(조건이 다음 줄에 있는 안내문). 오탐률 확인 | 가설 |
| L06 | 날짜·시각 근거 줄의 라벨 | 집중 | 근거 줄에 **출력·발급·발송·인쇄** 같은 라벨이 있으면 예약 일시로 확정하지 않음. R05는 날짜가 인용문과 일치하는지만 봄 | 날짜·시각 근거 글 | 확인 필요, 사유 `ambiguous` | 폴더 정리 규칙: 메시지 발송·출력 시각은 예약 일시가 아님 | 실제 문서 DEV에서 빈도 확인. 라벨 목록은 DEV로만 정함 | 가설 |
| L07 | 시각 간 선후 관계 | 기본 | 도착 시각이 예약 시각보다 **늦거나**, 접수 시각이 예약 이후인가 | 같은 이벤트의 `times` | 확인 필요, 사유 `conflict` | R06은 한 시각 안의 끝<시작만 봄 | 합성 케이스 | 가설 |
| L08 | 집중 항목 선택적 재확인 | 집중 | 위 검사에서 걸린 집중 항목만 한 번 더 확인(예: 다른 경로의 값과 대조). 모든 문서를 다시 호출하지 않음 | L01~L07 결과 | 그래도 불일치면 사용자 확인 | 정리안 공통 합의: 필요한 항목만 선택적 재검증 | 비용·시간 측정과 함께 11/29 이후 | 가설 |

### 2-B. 11/28 재판정 (`main` `017023e` 코드 기준, 실행 안 함)

| ID | 재판정 | 근거 |
| --- | --- | --- |
| L01 | **남음** | `_Checker.confidence`는 같은 필드·같은 값인 커스텀 점수만 찾음. 두 경로 값이 **다를 때** 비교하는 코드는 없음. 단 커스텀 모델 결과가 아직 없어 실제 빈도 불명 |
| L02 | **남음** | `kind`는 허용값 검사만 함(R09). R22는 "예상 시각"만 다룸 |
| L03 | **일부만 처리** | R23(진료 후 안내문의 현재 진료일), R24(체크 선택 검사의 위치 인접성)가 있음. 날짜·시각·검사명이 **같은 근거 영역**인지 보는 일반 검사는 없음 |
| L04 | **제거** | R26: 준비사항·문의처에도 `weak_text`가 적용됨 (11/26 판단 정정) |
| L05 | **좁혀서 남음** | `instruction_validation.py`가 문장 경계·누락을 다룸. 단 "인용 줄 **밖 인접 줄**의 조건"은 코드에서 못 찾음. DEV 사례로 빈도부터 확인 |
| L06 | **남음** | `출력·발급·발송·인쇄` 라벨 검사를 코드에서 못 찾음. R23은 "진료일" 머리글만 다룸 |
| L07 | **남음** | 시각 간 선후(도착>예약, 접수>예약) 검사를 못 찾음 (R06은 한 시각 안의 끝<시작만) |
| L08 | 보류 | L01~L07이 정해진 뒤 |

**남은 후보: L01, L02, L03(일반형), L05(좁힘), L06, L07.** 모두 아직 가설이며, 실제 DEV 오류가 있어야 규칙으로 올린다.

**구현 위치에 대한 메모(제안):** 서버 코드는 다른 팀원 담당이므로, 레이어는 `VisitPlan` JSON과 근거 목록을 입력으로 받아 JSON을 돌려주는 **별도 모듈**로 만들고 호출 지점만 협의하는 방식이 충돌이 적다.

### 이 표에서 제외한 것 (다른 담당 몫)

| 내용 | 담당 | 이유 |
| --- | --- | --- |
| 같은 예약의 문서 간 중복·충돌 | 문서 통합 담당 | 문서 사이의 통합 |
| 날짜 없는 문서·복수 예약의 추출 방식 | OCR·추출 담당 | 한 문서 안의 추출 |
| 실패한 문서만 다시 처리 | 서버 통합 담당 | 요청 처리 |
| 안내의 연결·해제 저장 | 문서 통합 담당 | 안내 연결 로직 |

## 3. 규칙 한 건 작성 틀

```
ID:
대상(필드/항목):            중요도: 집중 | 기본
검사 내용:
입력(어느 데이터를 보나):
통과: 
실패 시 결과: 확정 유지 | 확인 필요(값 유지) | 보류(값 null) | 이벤트 제거
review_reason: (기존 코드 목록에서 선택, 새 값 요청은 금지)
기존 코드와 겹침: 없음 | 부분(어디) | 전부(어디)
근거(왜 필요한가):
시험 방법: 합성 케이스 N건 / DEV 빈도
오탐 시 위험: 불필요한 확인 요청이 늘어남 (측정: 불필요한 확인 요청 비율)
상태: 가설 | DEV 확인 | 확정 | 폐기
담당에게 알릴 것:
```

## 4. 확인 순서 (오늘~11/27)

1. ~~1번 표의 "확인 전" 테스트 이름을 `server/tests`에서 직접 대조~~ **완료(이름 대조, 본문은 안 읽음)**
2. 서버 오프라인 테스트를 로컬에서 실행해 통과 여부 확인 **← 로컬 Python 환경 준비 필요(아래 6번)**
3. ~~"읽으면서 눈에 띈 점" 3가지를 코드로 확인~~ **완료(코드 읽기)**
4. 확인한 만큼 2번 표의 상태를 `가설` → `확인됨/이미 있음`으로 갱신, 이미 있는 규칙은 제거
5. 남은 규칙의 합성 케이스 설계 → 11/27 구현

## 5. 알아 둘 제약

- **구현 위치는 미정입니다.** 서버(`server/`) 안에 넣으면 서버 통합 담당·UI·UX 담당과 협의해야 하고, 평가 쪽 후처리로 두면 채점에서만 효과가 보입니다. 이 표는 규칙을 정하는 문서이고 위치는 구현 전에 협의합니다.
- 규칙을 늘릴수록 **불필요한 확인 요청이 늘어납니다.** 채점 설계의 "불필요한 확인 요청 비율"로 규칙마다 비용을 재고, 효과가 작은 규칙은 뺍니다.
- 규칙의 키워드 목록(L02, L05, L06)과 임계값은 **DEV로만 정하고 TEST로 고치지 않습니다.**

## 6. 서버 테스트 실행 준비 (아직 안 함)

- 현재 PC에는 Python 3.12.7이 있고 `fastapi`가 설치되어 있지 않음. 팀의 문서 기준 환경은 **Python 3.11**(Linux 3.11.18, Windows 3.11.9)이다.
- 저장소 문서의 명령: `python -m pip install -r requirements.txt -r server/requirements-dev.txt` → `python -m pip check` → `python -B tools/run_offline_checks.py`
- 위 테스트는 외부 통신을 막고 Azure 키 없이 돌아간다. (실행 스크립트가 `AZURE_`, `BLOB_`, `DI_` 환경변수를 지움)
- 설치는 저장소 안 `.venv`(git 제외)에 하고, 3.12로 의존성이 맞지 않으면 3.11을 따로 준비해야 한다.

## 7. DEV 30건 관찰 (11/28, 가림본 30건에 Vision 실호출 후 B0와 B 비교)

- 날짜·예약 시각의 정답 값 84개에서 **B0(검증 전)와 B(현재 서버 검증) 모두 틀린 확정이 0건**이다. 2절의 후보 L01~L07은 이 표본에서 **실제 사례가 나오지 않았다**. 의심했던 한 건(`DUM_0058`의 도착 시각)은 원본을 확인해 보니 모델이 맞고 정답 시트가 틀린 것이었다.
- B는 맞는 날짜·예약 시각을 B0보다 5개 더 확인 필요로 돌렸다(불필요한 확인 요청 3개 대 8개). 원인은 두 가지다.
  - 한 문서(`DUM_0030`)에서 3개: 모델이 한 일정의 근거 종류를 `selected_exam`으로 잘못 표시했는데 선택 표시(체크박스)가 근거에 없어서 R24가 그 일정의 값(날짜, 예약 시각 `10:50`)을 `insufficient_evidence`로 바꿨고, 예약 시각 `14:00`은 OCR 점수가 낮아 R13이 `low_confidence`로 바꿨다.
  - 두 문서(`DUM_0148`, `DUM_0149`)에서 2개: 원문이 `07시\n30분`, `07시\n00분`처럼 오전·오후가 없는 시각이라 R21이 확정하지 않았다. 모델 값(`07:30`, `07:00`)은 정답이었다.
- 기본 필드에서도 2개(`DUM_0030` 일정명, `DUM_0114` 도착 시각)가 더 확인 필요가 됐다.
- 정답 시트에 정정 흔적(취소선, 덮어쓴 값)으로 기록된 문서가 없다(`수정 흔적` 열이 전부 비어 있다). 원문에는 X 표시 등이 있는 문서가 있어 날짜·시각을 정정한 문서가 있는지는 확인하지 못했다.
- 표본이 30건이고 한 번만 실행한 결과라 이 관찰을 일반화하지 않는다.

### 7-B. 이 관찰에서 나온 후보 (가설, 사례 2건)

| ID | 대상 | 검사 | 근거 | 주의 |
| --- | --- | --- | --- | --- |
| L09 | 예약 시각의 오전·오후 | 앞자리를 0으로 채운 시(`07시 30분`, `07시 00분`)는 24시간 표기이므로 오전·오후가 모호하지 않다고 보고 R21의 보류를 풀어 줌 | `DUM_0148`, `DUM_0149`: 모델이 맞은 값을 서버가 보류함 | 사례가 2건뿐이다. `7시`처럼 0이 없으면 해당하지 않는다. R21은 서버 코드(검증 담당과 협의 필요)이고, 레이어에서 풀면 확인 요청은 줄지만 안전 검증을 약하게 하는 것이므로 DEV에서 더 확인하고 정한다 |
