# 더미 문서 대장

가림 이미지의 OCR 원문과 문서별 관찰 기록을 보관한다. 앱 API와 학습 라벨은 변경하지 않는다.

## 실행

프로젝트 루트에서 OCR·Vision 의존성이 설치된 Python을 사용한다. 환경 변수는 `server/.env`, 루트 `.env` 순서로 읽는다.

```powershell
python tools/document_catalog.py inventory
python tools/document_catalog.py analyze --selection data/document-catalog/drive-20261123/pilot-selection.json
python tools/document_catalog.py search --query 손글씨
python tools/document_catalog.py search --min-appointments 2
python tools/document_catalog.py search --feature handwriting
python tools/document_catalog.py search --date-state absent
python tools/document_catalog.py index
python tools/document_catalog.py cost
python -m tools.catalog_report
```

- `inventory`: 이미지 해시·출처·기존 데이터 배정을 수집한다. API 호출 없음.
- `analyze`: 선택 파일의 `document_ids`에 지정한 문서만 Layout·Vision으로 분석한다. API 과금 발생.
- `search`: 저장된 `index.jsonl`만 검색한다. API 호출 없음.
- `index`: 저장된 상세 기록에서 목록을 다시 만든다. API 호출 없음.
- `cost`: 저장된 호출 사용량과 지정 단가로 비용을 추정한다. 기본 단가는 가정값이며 실제 구독 단가를 확인해야 한다. `--price-layout`(1,000페이지당 USD), `--price-input`·`--price-output`(100만 토큰당 USD), `--exchange-rate`로 지정한다.
- `tools.catalog_report`: 전체 실행 전후 사용량, 처리 실패, 판독·근거 확인 대상을 집계한다. `before-full-run.json`이 있는 전체 분석 결과에 사용한다. 보고서의 비용은 기본 가정 단가로 계산한다.

파일 경로는 `--source`, `--output`, `--splits`로 지정한다. 출력은 `data/` 아래로 제한한다. 기본 분석 대상은 train/hold/dev 더미 문서다. `--include-validation`은 목록 작성에 한해 validation 더미를 포함한다. 기존 배정을 변경하거나 평가 정답으로 사용하지 않으며, 최종 TEST와 실제 환자 자료는 허용하지 않는다.

`--workers 2`로 최대 두 문서를 병렬 처리할 수 있다. 한 문서가 실패해도 나머지는 계속 처리한다. 명시적인 429 응답은 서버의 대기 시간을 따라 재시도하며, 응답 여부를 알 수 없는 시간 초과는 자동 재호출하지 않는다. 실패 기록은 문서 폴더의 `failure.json`과 목록에 남는다.

`--feature`는 관찰값이 present인 문서만 찾는다. uncertain은 포함하지 않는다. OCR 전문에서 구절을 찾을 때는 `rg "검색어" data/document-catalog/drive-20261123/documents -g ocr.txt`를 사용한다.

## 출력

기본 위치: `data/document-catalog/drive-20261123/`.

| 파일 | 내용 |
| --- | --- |
| `inventory.json` | 전체 이미지·출처·원본 관계·기존 배정·처리 정보 |
| `catalog.md`, `index.jsonl` | 전체 목록. 미분석 문서는 내용과 일정 개수가 미확인 상태 |
| `documents/<ID>/<이미지 해시>/detail.md`, `detail.json` | 문서 구성, 예약·기타 시각, 특징, 품질, 불확실성, 활용 후보 |
| 같은 폴더의 `layout-*.json`, `ocr.txt`, `ocr-input.json` | Layout 원본, 검색용 전문, 기존 OCR 연결 형식 |
| 같은 폴더의 `vision-*.json`, `evidence-map.json` | 모델 응답·사용량, OCR 근거 ID와 좌표 |
| 같은 폴더의 `review.json` | 검수 범위·판정·보완 사항. 자동 분석 원본과 별도 |
| `usage.jsonl` | 요청 시작·완료·실패, 페이지 수, 토큰, 처리시간 |

이미지·호출 설정·프롬프트·출력 규격이 같으면 기존 결과를 재사용한다. 결과가 없는 미완료 요청은 자동 재전송하지 않는다. `*.pending.json`이 남으면 요청 상태를 확인한 뒤 처리한다. 같은 파일명의 문서도 ID와 이미지 해시로 구별한다.

근거가 많은 표 문서는 Vision 요청에서 OCR 좌표 표현을 생략한다. 근거 ID·문자·체크 상태는 모두 전송하고 좌표는 원본과 `evidence-map.json`에 보존한다. 이 입력 표현도 캐시 설정에 기록한다.

`analyze --cached-only`는 저장된 결과로만 상세 기록을 재생성하며, 캐시가 없는 문서는 실패로 기록한다. 프롬프트·모델 설정을 바꿔 재분석하면 이전 응답 파일은 보존되고 현재 상세 기록이 갱신된다.

수동 가림 교체본이 있으면 같은 문서 ID의 분석 입력으로 사용하고 원래 출처를 보존한다. 병원별 폴더 이름과 이미지에 인쇄된 병원 이름은 별도 항목이다.

## 해석 기준

- 목록은 검색·선정 자료이며 정답 라벨이 아니다. 근거 ID 유효성 검사는 의미가 맞다는 보장이 아니다.
- `present`, `absent`, `uncertain`을 구분한다. 흐림, 가림, 공란, 잘림을 같은 사유로 합치지 않는다.
- 예약과 접수·도착·발행·운영 시각을 구분한다. 실제 예약인지 불명확하면 불확실성을 남긴다.
- 자동 분석 결과, 이미지 대조 기록, 사람의 승인은 구분한다. 원본 계보와 학습 배정은 기존 잠정 상태를 유지한다.
- 모델 응답은 검수 중 수정해 덮어쓰지 않는다. 보완은 `review.json`에 남긴다.
- 단가를 확인하지 않은 비용 계산은 추정치다. API 사용량과 청구 금액은 구분한다.
