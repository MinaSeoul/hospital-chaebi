import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path

from server.services.layout_ocr import prepare_layout_input

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "eval" / "fixtures"


class OcrExtensionTests(unittest.TestCase):
    def test_custom_evidence_is_scoped_to_file_and_document_page(self):
        fixture = Path(__file__).resolve().parent / 'fixtures'
        raw = json.loads((fixture / 'appointment_sample.layout.json').read_text(encoding='utf-8'))
        custom = json.loads((fixture / 'appointment_sample.custom.synthetic.json').read_text(encoding='utf-8'))
        outputs = []
        for number in (1, 2):
            file_id = f'appointment_sample_p{number:02d}'
            bundle = dict(custom, file_id=file_id)
            outputs.append(prepare_layout_input(
                raw, document_id='appointment_sample', file_id=file_id,
                image_ref=f'uploads/sample/p{number:02d}.jpg', page_number=number, custom_result=bundle,
            ))
        first, second = outputs
        self.assertTrue({item['id'] for item in first['evidence']}.isdisjoint(item['id'] for item in second['evidence']))
        self.assertTrue(all(item['page'] == 2 for item in second['evidence']))
        ids = {item['id'] for item in second['evidence']}
        for field in second['field_extraction']['fields']:
            self.assertTrue(set(field['evidence_ids']) <= ids)

    def setUp(self):
        self.raw = json.loads((FIXTURES / "appointment_sample.layout.json").read_text(encoding="utf-8"))
        self.custom = json.loads((FIXTURES / "appointment_sample.custom.synthetic.json").read_text(encoding="utf-8"))

    def prepare(self, raw=None, custom=None, **kwargs):
        return prepare_layout_input(
            self.raw if raw is None else raw, document_id="appointment_sample",
            file_id="appointment_sample_p01", image_ref="eval/fixtures/appointment_sample.png",
            custom_result=custom, **kwargs,
        )

    def codes(self, output):
        return {w["code"] for w in output["warnings"]}

    def test_no_custom_call_is_not_run_not_failure(self):
        output = self.prepare()
        self.assertEqual(output["field_extraction"]["status"], "not_run")
        self.assertEqual(output["field_extraction"]["fields"], [])
        self.assertEqual(output["processing_status"], "succeeded")
        self.assertFalse(output["quality"]["needs_review"])

    def test_custom_values_scores_and_evidence_preserved_without_mutation(self):
        original = copy.deepcopy(self.custom)
        output = self.prepare(custom=self.custom)
        fields = {f["name"]: f for f in output["field_extraction"]["fields"]}
        self.assertEqual(fields["appointment_date"]["value"], "2026-11-25")
        self.assertEqual(fields["appointment_time"]["value"], "09:30:00")
        self.assertEqual(fields["arrival_time"]["confidence"], 0.62)
        self.assertTrue(fields["arrival_time"]["needs_review"])
        self.assertFalse(fields["appointment_date"]["needs_review"])
        self.assertNotIn("exam_name", fields)
        evidence = {e["id"]: e for e in output["evidence"]}
        for field in fields.values():
            for ref in field["evidence_ids"]:
                self.assertEqual(evidence[ref]["kind"], "custom_field")
                self.assertEqual(evidence[ref]["text"], field["raw_text"])
                self.assertNotIn("spans", evidence[ref])  # Layout과 커스텀 응답의 문자 오프셋은 독립적이다.
        self.assertEqual(self.custom, original)

    def test_custom_is_separate_from_layout_identity(self):
        base = self.prepare()
        output = self.prepare(custom=self.custom)
        self.assertEqual(base["analysis_id"], output["analysis_id"])
        self.assertEqual(base["evidence"], output["evidence"][:8])
        old_id = output["field_extraction"]["analysis_id"]
        self.custom["result"]["documents"][0]["fields"]["department"]["confidence"] = 0.8
        self.assertNotEqual(old_id, self.prepare(custom=self.custom)["field_extraction"]["analysis_id"])

    def test_reordered_custom_field_keys_do_not_reassign_evidence_ids(self):
        original = self.prepare(custom=self.custom)
        fields = self.custom["result"]["documents"][0]["fields"]
        self.custom["result"]["documents"][0]["fields"] = dict(reversed(list(fields.items())))
        self.assertEqual(original, self.prepare(custom=self.custom))

    def test_wrong_image_identity_or_dimensions_does_not_merge_custom(self):
        for mutate in (lambda c: c.update(file_id="another-image"),
                       lambda c: c["result"]["pages"][0].update(width=500)):
            custom = copy.deepcopy(self.custom)
            mutate(custom)
            output = self.prepare(custom=custom)
            self.assertEqual(output["field_extraction"]["status"], "failed")
            self.assertIn("custom_image_mismatch", self.codes(output))
            self.assertEqual(len(output["evidence"]), 8)
            self.assertEqual(output["processing_status"], "partial")

    def test_failed_custom_response_preserves_usable_layout(self):
        self.custom["result"] = {"status": "failed", "error": {"message": "do not expose provider details"}}
        output = self.prepare(custom=self.custom)
        self.assertEqual(output["field_extraction"]["status"], "failed")
        self.assertEqual(output["ocr"]["text"], self.raw["content"])
        self.assertNotIn("do not expose", json.dumps(output))

    def test_custom_rest_success_wrapper_supported(self):
        direct = self.prepare(custom=self.custom)
        self.custom["result"] = {"status": "succeeded", "analyzeResult": self.custom["result"]}
        self.assertEqual(direct, self.prepare(custom=self.custom))

    def test_missing_custom_evidence_and_score_are_flagged_not_fabricated(self):
        field = self.custom["result"]["documents"][0]["fields"]["appointment_date"]
        for key in ("content", "confidence", "boundingRegions"):
            field.pop(key)
        output = self.prepare(custom=self.custom)
        candidate = output["field_extraction"]["fields"][0]
        self.assertIsNone(candidate["confidence"])
        self.assertEqual(candidate["evidence_ids"], [])
        self.assertIn("evidence_missing", candidate["review_reasons"])

    def test_one_bad_custom_field_keeps_other_fields(self):
        self.custom["result"]["documents"][0]["fields"]["appointment_date"] = "invalid"
        output = self.prepare(custom=self.custom)
        self.assertEqual(output["field_extraction"]["status"], "partial")
        self.assertEqual(len(output["field_extraction"]["fields"]), 5)
        self.assertIn("invalid_field", output["field_extraction"]["fields"][0]["review_reasons"])
        self.assertEqual(output["field_extraction"]["fields"][1]["value"], "09:30:00")

    def test_unsupported_nested_type_is_not_silently_coerced(self):
        field = self.custom["result"]["documents"][0]["fields"]["appointment_date"]
        field.update(type="array", valueArray=[{"valueString": "x"}])
        candidate = self.prepare(custom=self.custom)["field_extraction"]["fields"][0]
        self.assertIsNone(candidate["value"])
        self.assertIn("unsupported_value_type", candidate["review_reasons"])

    def test_multiple_custom_documents_do_not_overwrite_duplicate_field_names(self):
        self.custom["result"]["documents"].append(copy.deepcopy(self.custom["result"]["documents"][0]))
        output = self.prepare(custom=self.custom)
        self.assertEqual(len(output["field_extraction"]["fields"]), 10)
        ids = [e["id"] for e in output["evidence"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual({f["document_index"] for f in output["field_extraction"]["fields"]}, {0, 1})

    def test_low_word_score_links_to_line_by_azure_spans(self):
        word = next(w for w in self.raw["pages"][0]["words"] if w["span"]["offset"] >= 47)
        word["confidence"] = 0.32
        output = self.prepare()
        low = output["quality"]["low_confidence_words"][0]
        self.assertEqual(low["text"], word["content"])
        self.assertEqual(low["confidence"], 0.32)
        self.assertEqual(low["evidence_ids"], [output["evidence"][2]["id"]])
        self.assertEqual(output["ocr"]["string_index_type"], "textElements")
        self.assertTrue(output["quality"]["needs_review"])
        self.assertEqual(output["processing_status"], "succeeded")

    def test_threshold_is_configurable_not_hardcoded_accuracy(self):
        self.raw["pages"][0]["words"][0]["confidence"] = 0.6
        self.assertIn("low_word_confidence", self.codes(self.prepare()))
        self.assertNotIn("low_word_confidence", self.codes(self.prepare(review_threshold=0.5)))
        for invalid in (-0.1, 2, True, float("nan")):
            with self.assertRaisesRegex(ValueError, "review_threshold"):
                self.prepare(review_threshold=invalid)

    def test_handwriting_hint_only_attaches_to_overlapping_text(self):
        line = self.raw["pages"][0]["lines"][3]
        self.raw["styles"] = [{"isHandwritten": True, "confidence": 0.7, "spans": line["spans"]}]
        output = self.prepare()
        self.assertEqual(output["evidence"][2]["style_hints"], [])
        self.assertEqual(output["evidence"][3]["style_hints"][0]["confidence"], 0.7)
        self.assertTrue(output["evidence"][3]["style_hints"][0]["is_handwritten"])
        self.assertEqual(output["evidence"][3]["source"], "unknown")

    def test_empty_recognition_is_reviewable(self):
        self.raw.update(content="", paragraphs=[])
        self.raw["pages"][0].update(lines=[], words=[])
        output = self.prepare()
        self.assertIn("no_text_recognized", self.codes(output))
        self.assertEqual(output["evidence"], [])
        self.assertTrue(output["quality"]["needs_review"])

    def test_missing_word_confidence_is_not_a_success_score(self):
        self.raw["pages"][0]["words"][0].pop("confidence")
        output = self.prepare()
        self.assertIn("word_confidence_unavailable", self.codes(output))
        word = output["quality"]["low_confidence_words"][0]
        self.assertIsNone(word['confidence'])
        self.assertTrue(word['evidence_ids'])
        self.assertTrue(word['spans'])

    def test_malformed_optional_item_keeps_other_content(self):
        self.raw["tables"] = [None, {"rowCount": 0}]
        self.raw["pages"][0]["selectionMarks"] = [None]
        self.raw["styles"] = [None]
        self.raw["pages"][0]["lines"].insert(0, None)
        output = self.prepare()
        self.assertEqual(len(output["evidence"]), 8)
        self.assertEqual(output["processing_status"], "partial")
        self.assertEqual([t["status"] for t in output["tables"]], ["failed", "failed"])
        self.assertTrue({"line_failed", "style_invalid", "table_failed", "selection_mark_failed"} <= self.codes(output))

    def test_partial_table_example_retains_good_cell(self):
        scenario = json.loads((FIXTURES / "appointment_sample.review.synthetic.layout.json").read_text(encoding="utf-8"))
        output = self.prepare(raw=scenario)
        self.assertEqual(output["processing_status"], "partial")
        self.assertEqual(output["tables"][0]["status"], "partial")
        self.assertEqual(len(output["tables"][0]["cells"]), 1)
        self.assertEqual(len(output["evidence"]), 9)
        self.assertTrue({"table_cell_failed", "low_word_confidence"} <= self.codes(output))

    def test_cli_protects_custom_input_from_overwrite(self):
        custom = FIXTURES / "appointment_sample.custom.synthetic.json"
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "eval" / "convert_layout.py"),
                               str(FIXTURES / "appointment_sample.layout.json"), "--image-ref", "sample.png",
                               "--custom-result", str(custom), "--output", str(custom)],
                              capture_output=True, encoding="utf-8", cwd=ROOT)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("입력 원본", proc.stderr)


if __name__ == "__main__":
    unittest.main()
