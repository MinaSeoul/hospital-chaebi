"""OCR 예시 파일을 재생성한다."""

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server.services.layout_ocr import prepare_layout_input  # noqa: E402

FIXTURES = ROOT / "eval" / "fixtures"
DOC_ID = "appointment_sample"
FILE_ID = f"{DOC_ID}_p01"


def write(name: str, value: dict) -> None:
    (FIXTURES / name).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def prepare(raw: dict, name: str, custom=None) -> dict:
    return prepare_layout_input(
        raw, document_id=DOC_ID, file_id=FILE_ID,
        image_ref="eval/fixtures/appointment_sample.png",
        raw_result_ref=f"eval/fixtures/{name}", custom_result=custom,
    )


def main() -> None:
    raw_name = "appointment_sample.layout.json"
    raw = json.loads((FIXTURES / raw_name).read_text(encoding="utf-8"))
    write("appointment_sample.ocr-input.json", prepare(raw, raw_name))

    fields = {}
    specs = [
        ("appointment_date", 2, "date", "valueDate", "2026-11-25", 0.97),
        ("appointment_time", 3, "time", "valueTime", "09:30:00", 0.94),
        ("arrival_time", 4, "time", "valueTime", "09:00:00", 0.62),
        ("department", 5, "string", "valueString", "내과", 0.95),
        ("location", 6, "string", "valueString", "본관 2층 내과 접수", 0.96),
    ]
    for name, line_index, kind, key, value, confidence in specs:
        line = raw["pages"][0]["lines"][line_index]
        fields[name] = {
            "type": kind, key: value, "content": line["content"], "confidence": confidence,
            "boundingRegions": [{"pageNumber": 1, "polygon": line["polygon"]}],
            "spans": line["spans"],
        }
    custom_name = "appointment_sample.custom.synthetic.json"
    custom = {
        "fixture_note": "커스텀 추출 테스트용 합성 응답",
        "file_id": FILE_ID,
        "raw_result_ref": f"eval/fixtures/{custom_name}",
        "result": {
            "apiVersion": raw["apiVersion"], "modelId": "synthetic-appointment",
            "content": raw["content"], "stringIndexType": raw["stringIndexType"],
            "pages": [{k: raw["pages"][0][k] for k in ("pageNumber", "width", "height", "unit")}],
            "documents": [{"docType": "synthetic_appointment", "fields": fields}],
        },
    }
    write(custom_name, custom)
    write("appointment_sample.custom.synthetic.ocr-input.json", prepare(raw, raw_name, custom))

    scenario = copy.deepcopy(raw)
    scenario["fixture_note"] = "부분 실패·인식 불확실성 테스트용 합성 입력"
    word = next(w for w in scenario["pages"][0]["words"] if w["span"]["offset"] >= 47)
    word["confidence"] = 0.32
    line = scenario["pages"][0]["lines"][3]
    scenario["styles"] = [{"isHandwritten": True, "confidence": 0.9, "spans": line["spans"]}]
    scenario["tables"] = [{
        "rowCount": 1, "columnCount": 2,
        "boundingRegions": [{"pageNumber": 1, "polygon": line["polygon"]}],
        "cells": [
            {"rowIndex": 0, "columnIndex": 0, "content": line["content"], "spans": line["spans"],
             "boundingRegions": [{"pageNumber": 1, "polygon": line["polygon"]}]},
            {"rowIndex": 3, "columnIndex": 1, "content": "범위가 잘못된 합성 셀"},
        ],
    }]
    scenario_name = "appointment_sample.review.synthetic.layout.json"
    write(scenario_name, scenario)
    write("appointment_sample.review.synthetic.ocr-input.json", prepare(scenario, scenario_name))
    print("예시 생성 완료: 입력 2개, 출력 3개.")


if __name__ == "__main__":
    main()
