import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import document_catalog as catalog


class CatalogTests(unittest.TestCase):
    def test_validation_opt_in_never_allows_final_test(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'image.jpg').write_bytes(b'image')
            item = {'id': 'one', 'source_kind': 'team_dummy', 'split': {'value': 'validation'},
                    'image_path': 'image.jpg', 'image_sha256': catalog.digest(b'image')}
            with patch.object(catalog, 'ROOT', root):
                with self.assertRaises(ValueError):
                    catalog.check_selection([item], ['one'])
                self.assertEqual(catalog.check_selection([item], ['one'], True), [item])
                item['split']['value'] = 'test'
                with self.assertRaises(ValueError):
                    catalog.check_selection([item], ['one'], True)

    def test_batch_keeps_processing_after_one_failure(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            items = [{'id': name, 'file': name, 'image_sha256': name * 64} for name in ['a', 'b']]
            def run(output, item, client, cached_only):
                if item['id'] == 'a':
                    raise TimeoutError()
                return {'analysis': {'usage': {'prompt_tokens': 3, 'completion_tokens': 2}}, 'reference_issues': []}
            with patch.object(catalog, 'analyze', side_effect=run) as analyze, patch.object(catalog, 'build_index'):
                failures = catalog.analyze_batch(root, items, None, items, workers=2)
            self.assertEqual(analyze.call_count, 2)
            self.assertEqual([f['id'] for f in failures], ['a'])
            self.assertTrue((catalog.version_dir(root, items[0]) / 'failure.json').exists())

    def test_unknown_network_failure_is_not_retried(self):
        with patch.object(catalog, 'wait_for_vision'), patch.object(catalog, 'call_vision', side_effect=TimeoutError()) as call:
            with self.assertRaises(TimeoutError):
                catalog.call_with_throttle_retry(None, {'id': 'one'}, {}, None)
            self.assertEqual(call.call_count, 1)

    def test_dateless_guide_is_not_a_processing_error(self):
        from tools.catalog_report import review_reasons
        record = {'reference_issues': [], 'description': {
            'quality': {'readability': 'clear', 'blur': {'state': 'absent'}, 'crop': {'state': 'absent'}},
            'date_state': 'absent', 'appointments': [], 'unresolved': []}}
        self.assertEqual(review_reasons(record), ([], []))

    def test_compact_evidence_keeps_all_ids_text_and_selection_states(self):
        evidence = [{'kind': 'line', 'text': str(n) + ' text', 'bbox': [0.123456789] * 8} for n in range(500)]
        evidence.append({'kind': 'selection_mark', 'text': '', 'state': 'selected'})
        payload, encoding = catalog.evidence_payload({'evidence': evidence})
        self.assertEqual(encoding, 'compact-lines-v1')
        lines = payload.splitlines()[1:]
        self.assertEqual(len(lines), len(evidence))
        self.assertTrue(lines[-1].endswith('|selected'))
        for n, item in enumerate(evidence, 1):
            self.assertIn(f'E{n}|{item["kind"]}|{json.dumps(item["text"], ensure_ascii=False)}', lines[n - 1])

    def test_image_revision_changes_artifact_location(self):
        one = {'id': 'same', 'image_sha256': 'a' * 64}
        two = {'id': 'same', 'image_sha256': 'b' * 64}
        self.assertNotEqual(catalog.version_dir(Path('out'), one), catalog.version_dir(Path('out'), two))

    def test_unknown_evidence_is_reported(self):
        description = {'appointments': [{'evidence_ids': ['E1', 'E9']}]}
        self.assertEqual(catalog.validate_references(description, {'E1': {}}),
                         ['appointments[0]: unknown evidence E9'])

    def test_metadata_order_does_not_change_cache_key(self):
        self.assertEqual(catalog.fingerprint({'a': 1, 'b': 2}), catalog.fingerprint({'b': 2, 'a': 1}))
        self.assertNotEqual(catalog.fingerprint({'prompt': 'v1'}), catalog.fingerprint({'prompt': 'v2'}))

    def test_search_does_not_treat_uncertain_or_unprocessed_as_present(self):
        rows = [
            {'id': 'unknown', 'appointment_count': None, 'features': {}, 'date_state': None},
            {'id': 'uncertain', 'appointment_count': 2, 'features': {'handwriting': 'uncertain'}, 'date_state': 'mixed'},
            {'id': 'match', 'appointment_count': 2, 'features': {'handwriting': 'present'}, 'date_state': 'present'},
        ]
        self.assertEqual([r['id'] for r in catalog.search_rows(rows, min_appointments=2, feature='handwriting')], ['match'])
        self.assertEqual([r['id'] for r in catalog.search_rows(rows, date_state='absent')], [])

    def test_review_is_invalidated_by_analysis_or_image_change(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            catalog.save(directory / 'review.json', {'status': 'spot_checked', 'vision_config_hash': 'v1',
                                                     'image_sha256': 'img1', 'notes': []})
            self.assertEqual(catalog.load_review(directory, 'v1', 'img1')['status'], 'spot_checked')
            self.assertEqual(catalog.load_review(directory, 'v2', 'img1')['status'], 'stale_review')
            self.assertEqual(catalog.load_review(directory, 'v1', 'img2')['status'], 'stale_review')

    def test_unprocessed_document_is_not_reported_as_empty(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            item = {'id': 'd-one', 'file': 'hospital/one.jpg', 'folder_hospital': 'hospital',
                    'group_id': 'hospital/one', 'split': {'value': 'train', 'status': 'provisional'},
                    'image_sha256': 'a' * 64, 'image_path': 'images/one.jpg'}
            with patch.object(catalog, 'ROOT', root):
                rows = catalog.build_index(root, [item])
            self.assertIsNone(rows[0]['appointment_count'])
            self.assertIsNone(rows[0]['summary'])
            self.assertEqual(rows[0]['status'], 'not_analyzed')
            self.assertEqual(json.loads((root / 'index.jsonl').read_text(encoding='utf-8'))['id'], 'd-one')


if __name__ == '__main__':
    unittest.main()
