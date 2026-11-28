# A/B/C 실행기 (B0 · B · C)

가림 이미지 한 장에 대해 OCR(Layout) → Vision을 **한 번만** 부르고, 같은 응답에서 비교군 출력을 만든다. 채점은 `eval/score.py`가 맡는다.

| 비교군 | 만드는 방법 | 추가 호출 |
| --- | --- | --- |
| B0 | Vision 원 출력(검증 전). 값은 바꾸지 않고 `status`만 `needs_review`로 옮김 | 없음 |
| B | `server/services/plan_builder.build_plan`(현재 `main`의 서버 검증) | 없음 |
| C | B에 검증·최적화 레이어를 적용 (`--layer 모듈:함수`, 레이어가 없으면 C는 만들지 않음) | 없음 |
| A | 상용 멀티모달 단독. **모델 미확정이라 아직 없음** | - |

## 실행 (저장소 루트에서)

기본은 **점검만** 한다. Azure를 호출하지 않고, 몇 건을 호출하게 되는지와 추정 비용만 보여 준다.

```powershell
python eval/run_variants.py --usage 학습 --max-docs 3
```

실제로 부르려면 `--execute`를 붙인다. 비용이 발생하므로 대상 문서와 추정 비용을 확인한 뒤 실행한다.

```powershell
python eval/run_variants.py --usage 학습 --max-docs 3 --execute --max-cost-krw 500
```

그다음 채점한다.

```powershell
python eval/score.py --events data/eval/events.csv --docs data/eval/docs.csv `
  --variant B0=data/eval/runs/B0 --variant B=data/eval/runs/B --out data/eval/results/dev `
  --usage 학습
```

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
| `--usage` | 실행할 용도 값. 기본은 `dev`. 현재 시트는 전부 `학습`이라 `--usage 학습`이 필요 |
| `--final-test` | 용도가 `test`인 문서는 이 옵션이 있어야 실행한다 (TEST로 규칙을 고치는 것을 막기 위함) |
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
| `manifests/run-*.json` | 실행 기록: git 커밋, 설정 해시, 문서별 호출 여부·토큰·시간·실패 사유, 추정 비용 |

## 안전 장치

- `--execute` 없이는 어떤 호출도 하지 않는다.
- 문서 하나가 실패해도 나머지는 계속하고, **같은 실행에서 실패한 호출을 자동으로 다시 보내지 않는다** (응답 여부를 알 수 없는 시간 초과의 중복 과금 방지).
- 비용 단가는 가정값이다(Layout 20원은 팀 11/23 시험 수치에서 뺀 값으로 실측하지 않았고, Vision은 11/28 DEV 8건 실측 평균 약 51원, 토큰 단가는 `run_vision.py`의 기본값). 실제 구독 단가를 확인해 `--price-input`, `--price-output`, `--est-*`로 맞춘다.
- 평가 정답이나 비교군 출력은 git에 올리지 않는다(`data/`는 제외).

## 시험

```powershell
python -B -X utf8 -m unittest eval.test_run_variants
```

서버의 실제 `build_plan`과 가짜 OCR·Vision 응답으로 돌려서, B0는 틀린 값을 그대로 확정으로 두고 B는 근거와 다른 값을 걸러내는지까지 확인한다. 외부 통신은 없다.
