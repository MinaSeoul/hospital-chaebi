# A/B/C 실행기 (B0 · B · C)

가림 이미지 한 장에 대해 OCR(Layout) → Vision을 **한 번만** 부르고, 같은 응답에서 비교군 출력을 만든다. 채점은 `eval/score.py`가 맡는다.

| 비교군 | 만드는 방법 | 추가 호출 |
| --- | --- | --- |
| B0 | Vision 원 출력(검증 전). 값은 바꾸지 않고 `status`만 `needs_review`로 옮김 | 없음 |
| B | `server/services/plan_builder.build_plan`(현재 `main`의 서버 검증) | 없음 |
| C | B에 검증·최적화 레이어를 적용 (`--layer 모듈:함수`, 레이어가 없으면 C는 만들지 않음) | 없음 |
| A | 상용 멀티모달 단독. 가린 이미지만 보내고 OCR·근거 ID·서버 검증을 쓰지 않음 (`eval/run_variant_a.py`). **모델이 확정되기 전에는 호출하지 않음** | 별도 1회 |

## 실행 (저장소 루트에서)

기본은 **점검만** 한다. Azure를 호출하지 않고, 몇 건을 호출하게 되는지와 추정 비용만 보여 준다.

```powershell
python eval/run_variants.py --max-docs 3
```

실제로 부르려면 `--execute`를 붙인다. 비용이 발생하므로 대상 문서와 추정 비용을 확인한 뒤 실행한다.

```powershell
python eval/run_variants.py --max-docs 3 --execute --max-cost-krw 500
```

그다음 채점한다. 평가시트의 `용도`는 `dev`/`test`이고 기본 실행 대상은 `dev`다. 사람 확인 전 정답(`미확인`)도 채점하려면 `--include-unconfirmed`를 붙인다.

```powershell
python eval/score.py --events data/eval/events.csv --docs data/eval/docs.csv `
  --variant B0=data/eval/runs/B0 --variant B=data/eval/runs/B --out data/eval/results/dev `
  --usage dev --include-unconfirmed
```

## 비교군 A 실행 (`eval/run_variant_a.py`)

A는 "범용 AI 단독" 기준선이다. 같은 가림 이미지를 모델에 그대로 보내고 같은 출력 항목(일정, 시각, 준비사항, 문의처)을 받는다. 우리 파이프라인의 OCR 줄 목록, 근거 ID, 도메인 규칙, 서버 검증은 쓰지 않는다. 확인 필요 표시는 요구하지 않으므로 값이 있으면 채점기가 확정으로 본다.

```powershell
# 점검만 (호출 없음)
python eval/run_variant_a.py --ids-file data/eval/dev_candidates_30_2026-11-28.txt
# 실제 호출 (모델 확정 후, 비용 발생)
python eval/run_variant_a.py --ids-file ... --deployment <배포이름> --execute --max-cost-krw 1500
```

- **`--deployment`를 지정하지 않으면 `--execute`를 거절한다.** A 모델은 팀에서 확정한 뒤 지정한다. 접속 값은 `A_AZURE_OPENAI_ENDPOINT/KEY`가 있으면 그것을, 없으면 `AZURE_OPENAI_ENDPOINT/KEY`(server/.env)를 쓰고 값은 출력하거나 기록하지 않는다.
- B0/B와 같은 안전 장치(점검 기본, 비용 한도, `test` 용도 잠금, 저장된 결과 재사용, 실패해도 계속, 자동 재호출 없음)를 쓴다. 저장된 결과는 이미지·모델·상세도·프롬프트·스키마가 같을 때만 다시 쓴다.
- 출력: `A/{문서ID}.plan.json`(채점기 입력), `A_raw/`(모델 원 출력과 사용량), `manifests/runA-*.json`(모델 이름, 프롬프트·스키마 해시, OCR 미사용 표시). 프롬프트와 스키마(`variant_a.py`)는 한 번 정하면 바꾸지 않는다.
- 채점은 `--variant A=data/eval/runs/A`를 더해서 한다.
- 공정성 메모: A에는 OCR이 없고 B에는 있다. 같은 이미지·모델 버전·출력 항목을 쓰도록 `--detail`을 B와 맞춘다. A가 B와 같은 모델이면 "OCR·검증의 효과", 다른 모델이면 "모델 차이"가 섞이므로 보고서에 어느 쪽인지 적는다.

## 입력

| 파일 | 내용 |
| --- | --- |
| `data/eval/id_map.csv` | `문서ID`, `가림본경로`, `경고` (가림 기록 JSON의 원본 드라이브 ID와 평가시트 `파일 링크`를 맞춰 만든 대응표) |
| `data/eval/masked/` | 가림본 이미지 폴더 |
| `data/eval/docs.csv` | 평가시트 ① 문서별 CSV. 용도(`용도` 열) 확인에 쓴다 |
| `server/.env` | Azure 접속 값. 이 도구는 값을 출력하거나 기록하지 않는다 |

## 옵션

| 옵션 | 내용 |
| --- | --- |
| `--ids`, `--ids-file` | 실행할 문서ID. 없으면 용도가 맞는 전체 |
| `--usage` | 실행할 용도 값. 기본은 `dev`. 평가시트의 `용도`는 `dev`/`test`(12/1 분할 확정)이고, `test`는 `--final-test`가 있어야 실행한다 |
| `--final-test` | 용도가 `test`인 문서는 이 옵션이 있어야 실행한다 (TEST로 규칙을 고치는 것을 막기 위함). **커밋되지 않은 변경이 있으면 `--execute`를 거절한다** (결과를 커밋 하나로 재현하기 위함. 점검만은 허용) |
| `--require-commit 커밋` | 이 커밋(수정)이 현재 코드(HEAD)에 포함됐는지 실행 기록에 남긴다. 여러 번 지정 가능. **포함 여부는 기록만 하고 막지 않으며**, 찾을 수 없는 커밋은 오류로 멈춘다 |
| `--max-docs` | 앞에서부터 이 개수까지 |
| `--max-cost-krw` | 추정 비용이 넘으면 실행하지 않고, 실행 중 넘으면 멈춘다 |
| `--ocr-dir` | 이미 있는 OCR 입력(`{문서ID}.ocr-input.json`)을 쓸 때. 있으면 Layout을 다시 부르지 않는다 |
| `--layer` | C용 레이어 `모듈:함수`. `함수(plan, context) -> plan`, context는 `document_id`, `raw_output`, `evidence` |

## 출력 (`--out`, 기본 `data/eval/runs`)

| 경로 | 내용 |
| --- | --- |
| `B0/`, `B/`, `C/` | `{문서ID}.plan.json` (채점기 입력) |
| `ocr/` | Layout 원본과 OCR 입력 JSON |
| `vision/` | Vision 원 출력, 사용량, 입력·설정 해시. 입력(이미지, 근거 줄, 배포, 프롬프트, 스키마)이 같으면 다시 부르지 않음 |
| `manifests/run-*.json` | 실행 기록: git 커밋·브랜치·커밋 전 변경 여부·`--require-commit`의 포함 여부, 설정 해시, 문서별 호출 여부·토큰·시간·실패 사유, 추정 비용 |

## 최종 평가에서 코드 상태 기록하기

B는 서버의 현재 검증 코드를 쓰므로 `main`이 바뀌면 결과가 달라진다. 최종 평가 때는 실행 기록에 **실행한 코드 커밋**과 **알려진 수정의 포함 여부**를 남긴다.

```powershell
python eval/run_variants.py --usage test --final-test --execute --require-commit 0d83be6 --require-commit <후속 수정 커밋>
```

- 실행 기록의 `git.head`, `git.branch`, `git.uncommitted_changes`, `git.included_commits`(커밋마다 `resolved`와 `included`)를 보고서에 옮긴다.
- 포함되지 않은 수정이 있어도 실행은 막지 않는다. 결과표에 "이 수정은 포함되지 않음"이라고 적는다.
- 비교군 A 실행기(`run_variant_a.py`)도 같은 옵션과 같은 기록을 쓴다.

## 안전 장치

- `--execute` 없이는 어떤 호출도 하지 않는다.
- 최종 TEST(`--final-test`)는 커밋되지 않은 변경이 있으면 실행하지 않는다.
- 문서 하나가 실패해도 나머지는 계속하고, **같은 실행에서 실패한 호출을 자동으로 다시 보내지 않는다** (응답 여부를 알 수 없는 시간 초과의 중복 과금 방지).
- 비용 단가는 가정값이다(Layout 20원은 팀 11/23 시험 수치에서 뺀 값으로 실측하지 않았고, Vision은 11/28 DEV 8건 실측 평균 약 51원, 토큰 단가는 `run_vision.py`의 기본값). 실제 구독 단가를 확인해 `--price-input`, `--price-output`, `--est-*`로 맞춘다.
- 평가 정답이나 비교군 출력은 git에 올리지 않는다(`data/`는 제외).

## 시험

```powershell
python -B -X utf8 -m unittest eval.test_run_variants eval.test_run_variant_a
```

서버의 실제 `build_plan`과 가짜 OCR·Vision 응답으로 돌려서, B0는 틀린 값을 그대로 확정으로 두고 B는 근거와 다른 값을 걸러내는지까지 확인한다. 외부 통신은 없다.
