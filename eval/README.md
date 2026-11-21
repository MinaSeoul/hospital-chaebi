# OCR

Azure Document Intelligence Layout 분석 및 결과 변환 도구.

## 실행

- 실행 위치: 프로젝트 루트
- 의존성: [requirements-ocr.txt](requirements-ocr.txt)
- 환경 변수: 루트 `.env`

```dotenv
DI_ENDPOINT=https://YOUR_RESOURCE_NAME.cognitiveservices.azure.com/
DI_KEY=YOUR_DOCUMENT_INTELLIGENCE_KEY
```

```powershell
.\.venv\Scripts\python.exe .\eval\run_layout.py --check
.\.venv\Scripts\python.exe .\eval\run_layout.py .\eval\fixtures\appointment_sample.png
```

- 입력: 개인정보를 가린 단일 이미지(pixel).
- `--check`: 로컬 설정·파일 검사.
- 출력: `data/ocr-results/`. 같은 파일명은 덮어쓴다.
- 저장된 응답 변환: `convert_layout.py`. 옵션은 각 명령의 `--help` 참조.

| 파일 | 내용 |
| --- | --- |
| `<이미지명>.ocr.txt` | 인식한 원문 |
| `<이미지명>.ocr.json` | Azure 원본 응답 |
| `<이미지명>.ocr-input.json` | 해석 단계 입력 |

## Python 연동

```python
from server.services.layout_ocr import prepare_layout_input

ocr_input = prepare_layout_input(
    layout_result.as_dict(),
    document_id="doc_01",
    file_id="file_01",
    image_ref="masked-images/file_01.png",
    raw_result_ref="ocr-results/doc_01.json",
)
```

같은 이미지의 커스텀 추출 응답은 `custom_result={"file_id": file_id, "result": custom_response.as_dict(), "raw_result_ref": result_ref}`로 전달한다.

| 결과 항목 | 형식·의미 |
| --- | --- |
| `evidence_id` | 문서·응답별 원문 근거 ID. 줄과 표 셀의 내용은 중복될 수 있음 |
| `bbox` | 분석 이미지 기준 `[왼쪽, 위, 오른쪽, 아래]`, 0~1. 위치 미상은 `null` |
| `spans` | 해당 OCR 응답 내 문자 범위(`ocr.string_index_type` 단위) |
| `processing_status=partial` | 일부 항목 처리 실패. 사용 가능한 결과와 `warnings` 반환 |
| `field_extraction.status` | 커스텀 추출 상태. 미전달 시 `not_run`, 실패해도 기본 OCR 유지 |
| `needs_review` | 문서·필드별 검토 표시. 인식 점수 기준은 `review_threshold`(기본 0.8) |

이미지 식별값·페이지·크기 오류 시 `ValueError` 예외가 발생한다.

## 검증

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s eval -p "test_*.py" -v
```

예시: [기본 OCR](fixtures/appointment_sample.ocr-input.json) · [커스텀 추출](fixtures/appointment_sample.custom.synthetic.ocr-input.json) · [부분 실패](fixtures/appointment_sample.review.synthetic.ocr-input.json).

기본 샘플: 가상 안내문의 Layout 응답. `.synthetic.*`: 변환·예외 처리 테스트용 합성 데이터.
