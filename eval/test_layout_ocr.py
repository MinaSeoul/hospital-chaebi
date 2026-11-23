import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from server.services.layout_ocr import prepare_layout_input

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "eval" / "fixtures" / "appointment_sample.layout.json"


def region(polygon=None):
    return [{"pageNumber": 1, "polygon": polygon or [60, 160, 600, 160, 600, 320, 60, 320]}]


class LayoutOcrTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def prepare(self, raw=None, document_id="sample"):
        return prepare_layout_input(
            self.raw if raw is None else raw, document_id=document_id,
            image_ref="eval/fixtures/appointment_sample.png", raw_result_ref="saved/raw.json",
        )

    def test_real_sample_preserves_text_input_and_image_identity(self):
        original = copy.deepcopy(self.raw)
        output = self.prepare()
        self.assertEqual(self.raw, original)
        self.assertEqual(output["ocr"]["text"], self.raw["content"])
        self.assertEqual(output["ocr"]["raw_result_ref"], "saved/raw.json")
        self.assertEqual((output["image"]["width_px"], output["image"]["height_px"]), (1200, 1600))
        self.assertEqual(output["image"]["file_id"], "sample_p01")
        self.assertEqual(len(output["evidence"]), 8)
        self.assertIn("도착 시각: 오전 9시", [e["text"] for e in output["evidence"]])
        self.assertEqual(output["warnings"], [])
        self.assertNotIn("field_hints", output)
        self.assertNotIn("schema_version", output)
        self.assertNotIn("events", output)

    def test_ids_stable_for_same_result_and_distinct_for_other_documents_or_results(self):
        first = self.prepare()
        self.assertEqual(first, self.prepare({"status": "succeeded", "analyzeResult": self.raw}))
        other = self.prepare(document_id="other")
        self.assertTrue({e["id"] for e in first["evidence"]}.isdisjoint(e["id"] for e in other["evidence"]))
        self.raw["content"] += " 수정"
        self.assertNotEqual(first["analysis_id"], self.prepare()["analysis_id"])

    def test_original_image_coordinates_not_rotated_twice(self):
        self.raw["pages"][0]["angle"] = 30
        output = self.prepare()
        self.assertEqual(output["evidence"][0]["bbox"], [0.05, 0.040625, 0.494167, 0.07125])
        self.assertEqual(output["evidence"][0]["source"], "unknown")

    def test_bad_polygons_keep_text_and_report_unknown_location(self):
        for polygon in (None, [1, 2, 3], [-1, 0, 10, 0, 10, 10],
                        [0, 0, 2000, 0, 2000, 10], [1, 1, 1, 1, 1, 1]):
            with self.subTest(polygon=polygon):
                self.raw["pages"][0]["lines"][0]["polygon"] = polygon
                output = self.prepare()
                self.assertIsNone(output["evidence"][0]["bbox"])
                self.assertEqual(output["warnings"][0]["item_id"], output["evidence"][0]["id"])

    def test_paragraph_then_content_fallback(self):
        self.raw["pages"][0].pop("lines")
        output = self.prepare()
        self.assertEqual(len(output["evidence"]), 8)
        self.assertEqual(output["evidence"][0]["kind"], "paragraph")
        self.raw.pop("paragraphs")
        output = self.prepare()
        self.assertEqual(len(output["evidence"]), 1)
        self.assertEqual(output["evidence"][0]["text"], self.raw["content"])
        self.assertIsNone(output["evidence"][0]["bbox"])

    def test_blank_image_does_not_invent_evidence(self):
        self.raw.update(content="", paragraphs=[])
        self.raw["pages"][0]["lines"] = []
        self.assertEqual(self.prepare()["evidence"], [])

    def test_table_cells_keep_grid_merges_text_and_evidence_links(self):
        self.raw["tables"] = [{"rowCount": 1, "columnCount": 2, "boundingRegions": region(), "cells": [
            {"rowIndex": 0, "columnIndex": 0, "columnSpan": 2, "kind": "columnHeader",
             "content": "가상 예약 표", "boundingRegions": region()},
        ]}]
        output = self.prepare()
        table = output["tables"][0]
        cell = table["cells"][0]
        evidence = {e["id"]: e for e in output["evidence"]}[cell["evidence_id"]]
        self.assertEqual((table["row_count"], table["column_count"], cell["column_span"]), (1, 2, 2))
        self.assertEqual(evidence["text"], "가상 예약 표")
        self.assertEqual(evidence["bbox"], [0.05, 0.1, 0.5, 0.2])
        self.assertEqual(evidence["kind"], "table_cell")

    def test_marks_preserve_selection_confidence_without_guessing_instruction(self):
        self.raw["pages"][0]["selectionMarks"] = [
            {"state": "selected", "confidence": 0.91, "polygon": region()[0]["polygon"]},
            {"state": "unselected", "confidence": 0.82},
            {"state": "new_unknown_state", "confidence": 5},
        ]
        output = self.prepare()
        marks = output["selection_marks"]
        self.assertEqual([m["state"] for m in marks], ["selected", "unselected", "unknown"])
        self.assertEqual(marks[0]["confidence"], 0.91)
        self.assertIsNone(marks[2]["confidence"])
        self.assertNotIn("applies_to", marks[0])
        for mark in marks:
            evidence = {e["id"]: e for e in output["evidence"]}[mark["evidence_id"]]
            self.assertEqual(evidence["kind"], "selection_mark")
            self.assertEqual(evidence["text"], "")

    def test_multiple_regions_use_enclosing_box(self):
        self.raw["pages"][0].pop("lines")
        self.raw["paragraphs"][0]["boundingRegions"] = region() + region([600, 320, 1200, 320, 1200, 640, 600, 640])
        self.assertEqual(self.prepare()["evidence"][0]["bbox"], [0.05, 0.1, 1.0, 0.4])

    def test_cross_page_regions_are_not_attached_to_wrong_image(self):
        self.raw["pages"][0].pop("lines")
        self.raw["paragraphs"][0]["boundingRegions"][0]["pageNumber"] = 2
        with self.assertRaisesRegex(ValueError, "다른 페이지|아닌 페이지"):
            self.prepare()

    def test_multipage_and_pdf_inputs_are_rejected_not_truncated(self):
        self.raw["pages"].append(copy.deepcopy(self.raw["pages"][0]))
        with self.assertRaisesRegex(ValueError, "이미지 한 장"):
            self.prepare()
        self.raw["pages"].pop()
        self.raw["pages"][0].update(unit="inch", width=8.5, height=11)
        with self.assertRaisesRegex(ValueError, "pixel"):
            self.prepare()

    def test_invalid_models_status_and_dimensions_fail_clearly(self):
        for status in ("running", "failed", None):
            with self.subTest(status=status), self.assertRaises(ValueError):
                self.prepare({"status": status, "analyzeResult": self.raw})
        other = copy.deepcopy(self.raw)
        other["modelId"] = "custom-model"
        with self.assertRaisesRegex(ValueError, "prebuilt-layout"):
            self.prepare(other)
        for width in (0, -1, True, 1.5, "1200"):
            with self.subTest(width=width), self.assertRaises(ValueError):
                self.raw["pages"][0]["width"] = width
                self.prepare()

    def test_nonfinite_json_and_missing_identity_rejected(self):
        self.raw["pages"][0]["angle"] = float("nan")
        with self.assertRaisesRegex(ValueError, "JSON"):
            self.prepare()
        with self.assertRaisesRegex(ValueError, "document_id"):
            self.prepare(document_id="")

    def test_invalid_table_grid_retains_lines_and_valid_cells(self):
        table = {"rowCount": 1, "columnCount": 1, "cells": [
            {"rowIndex": 0, "columnIndex": 0, "content": "표"},
        ]}
        self.raw["tables"] = [table]
        table["cells"][0]["columnSpan"] = 2
        output = self.prepare()
        self.assertEqual(output["processing_status"], "partial")
        self.assertEqual(len(output["evidence"]), 8)
        self.assertEqual(output["tables"][0]["status"], "failed")
        table["cells"][0].pop("columnSpan")
        table["cells"].append(copy.deepcopy(table["cells"][0]))
        output = self.prepare()
        self.assertEqual(output["processing_status"], "partial")
        self.assertEqual(len(output["tables"][0]["cells"]), 1)
        self.assertEqual(output["tables"][0]["status"], "partial")


class CommandTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "eval" / "convert_layout.py"),
                               *map(str, args)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")

    def test_custom_file_conversion_and_original_preserved(self):
        original = FIXTURE.read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.json"
            proc = self.run_cli(FIXTURE, "--image-ref", "eval/fixtures/appointment_sample.png", "--output", output)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(len(json.loads(output.read_text(encoding="utf-8"))["evidence"]), 8)
        self.assertEqual(FIXTURE.read_bytes(), original)

    def test_custom_input_requires_explicit_image(self):
        with tempfile.TemporaryDirectory() as directory:
            other_input = Path(directory) / "another.ocr.json"
            other_input.write_bytes(FIXTURE.read_bytes())
            proc = self.run_cli(other_input)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("--image-ref", proc.stderr)

    def test_default_command_uses_repository_fixture(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.json"
            proc = self.run_cli("--output", output)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            result = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(result["document_id"], "appointment_sample")
            self.assertEqual(result["image"]["file_id"], "appointment_sample_p01")
            self.assertEqual(result["ocr"]["raw_result_ref"], "eval/fixtures/appointment_sample.layout.json")

    def test_cli_refuses_overwriting_raw_result(self):
        proc = self.run_cli(FIXTURE, "--image-ref", "image.png", "--output", FIXTURE)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("입력 원본", proc.stderr)


class RunLayoutTests(unittest.TestCase):
    def test_online_command_reuses_one_response_and_saves_raw_before_preparing(self):
        from eval import run_layout

        raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
        result = SimpleNamespace(content=raw["content"], pages=raw["pages"], tables=[], as_dict=lambda: raw)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            with (patch.object(run_layout, "OUTPUT", output),
                  patch.object(run_layout, "load_dotenv"),
                  patch.object(run_layout, "DocumentIntelligenceClient") as client,
                  patch.dict(os.environ, {"DI_ENDPOINT": "https://example.cognitiveservices.azure.com/", "DI_KEY": "test-only"}),
                  patch.object(sys, "argv", ["run_layout.py"]),
                  redirect_stdout(io.StringIO())):
                # 상대 경로 계산을 위해 ROOT를 임시 폴더의 상위 경로로 맞춘다.
                with patch.object(run_layout, "ROOT", output.parent):
                    analyze = client.return_value.__enter__.return_value.begin_analyze_document
                    analyze.return_value.result.return_value = result
                    run_layout.main()
                    analyze.assert_called_once()
            self.assertEqual(json.loads((output / "appointment_sample.ocr.json").read_text(encoding="utf-8")), raw)
            prepared = json.loads((output / "appointment_sample.ocr-input.json").read_text(encoding="utf-8"))
            self.assertEqual(prepared["ocr"]["text"], raw["content"])
            self.assertEqual(len(prepared["evidence"]), 8)


if __name__ == "__main__":
    unittest.main()
