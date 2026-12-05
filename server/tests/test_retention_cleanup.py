import hashlib
import json
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from azure.core import MatchConditions
from azure.core.exceptions import ResourceModifiedError, ResourceNotFoundError

from server.services.retention import POLICY, effective_expiry, retain_sources
from server.services.retention_cleanup import sweep
from server.services.operations import OperationError
from server.schemas.visit_plan import VisitPlan
from server.tests.storage_fakes import MemoryContainer
from pathlib import Path

DOC = '11111111-1111-4111-8111-111111111111'
PLAN = '22222222-2222-4222-8222-222222222222'
OP = 'plan_' + 'a' * 64
NOW = datetime(2026, 12, 5, tzinfo=timezone.utc)
PAST = (NOW - timedelta(days=1)).isoformat()
FUTURE = (NOW + timedelta(days=60)).isoformat()


class CleanupContainer(MemoryContainer):
    def get_blob_client(self, name):
        def properties():
            return self.download_blob(name).properties
        return SimpleNamespace(get_blob_properties=properties)

    def delete_blob(self, name, *, etag, match_condition):
        assert match_condition == MatchConditions.IfNotModified
        with self.lock:
            if name not in self.files:
                raise ResourceNotFoundError('synthetic missing')
            if hashlib.sha256(self.files[name]).hexdigest() != etag:
                raise ResourceModifiedError('synthetic changed')
            del self.files[name]


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.uploads, self.results = CleanupContainer(), CleanupContainer()
        self.uploads.files[f'{DOC}/p01.jpg'] = b'photo'
        self.put(self.uploads, f'{DOC}/ocr.json', {'document_id': DOC})
        self.put(self.uploads, f'result-index/ocr/{DOC}.json', {'operation_id': 'ocr_' + 'b' * 64, 'expires_at': PAST})
        self.put(self.results, f'plans/{PLAN}.json', {'document_id': PLAN})
        self.put(self.results, f'result-index/plan/{PLAN}.json', {'operation_id': OP, 'expires_at': PAST})

    def put(self, container, name, value):
        container.files[name] = json.dumps(value).encode()

    def run_cleanup(self, **kwargs):
        return sweep(self.uploads, self.results, cutoff=NOW, **kwargs)

    def test_dry_run_does_not_change_any_blob(self):
        before = (dict(self.uploads.files), dict(self.results.files))
        counts = self.run_cleanup()
        self.assertEqual(counts['candidates'], 3)
        self.assertEqual(counts['deleted'], 0)
        self.assertEqual(before, (self.uploads.files, self.results.files))

    def test_apply_deletes_only_expired_payloads_and_keeps_metadata(self):
        for container in [self.uploads, self.results]:
            for prefix in ['operations/', 'analysis-history/', 'result-index/device-owners/', 'unrecognized/']:
                container.files[prefix + 'keep'] = b'metadata'
        counts = self.run_cleanup(apply=True)
        self.assertEqual(counts['deleted'], 3)
        self.assertIn(f'result-index/ocr/{DOC}.json', self.uploads.files)
        self.assertIn(f'retention/ocr/{DOC}.json', self.uploads.files)
        self.assertIn('operations/keep', self.results.files)
        with self.assertRaises(OperationError):
            effective_expiry(self.uploads, 'ocr', DOC, PAST)
        # Repeated execution is safe and does not delete the tombstone.
        self.assertEqual(self.run_cleanup(apply=True)['deleted'], 0)

    def test_future_source_extension_protects_photos_and_checkpoint(self):
        self.put(self.uploads, f'retention/ocr/{DOC}.json', {'policy': POLICY, 'expires_at': FUTURE})
        self.put(self.uploads, f'page-checkpoints/{DOC}.json', {})
        self.run_cleanup(apply=True)
        self.assertIn(f'{DOC}/p01.jpg', self.uploads.files)
        self.assertIn(f'page-checkpoints/{DOC}.json', self.uploads.files)

    def test_staged_plan_protects_its_sources_before_publication(self):
        self.put(self.results, f'staged-results/{OP}.json', {'expires_at': FUTURE, 'payload': {
            'document_id': PLAN, 'document': {'pages': [{'masked_image_id': DOC + '_p01'}]}}})
        self.run_cleanup(apply=True)
        self.assertIn(f'{DOC}/p01.jpg', self.uploads.files)
        self.assertIn(f'staged-results/{OP}.json', self.results.files)

    def test_unknown_expiry_and_malformed_staged_records_do_not_delete(self):
        del self.uploads.files[f'result-index/ocr/{DOC}.json']
        self.run_cleanup(apply=True)
        self.assertIn(f'{DOC}/p01.jpg', self.uploads.files)
        self.put(self.results, f'staged-results/{OP}.json', {'expires_at': 'bad', 'payload': {}})
        before = (dict(self.uploads.files), dict(self.results.files))
        with self.assertRaises(ValueError):
            self.run_cleanup(apply=True)
        self.assertEqual(before, (self.uploads.files, self.results.files))

    def test_extension_during_scan_is_rechecked_before_deletion(self):
        original = self.uploads.get_blob_client
        def client(name):
            blob = original(name)
            if name.endswith('.jpg'):
                self.put(self.uploads, f'retention/ocr/{DOC}.json', {'policy': POLICY, 'expires_at': FUTURE})
            return blob
        with patch.object(self.uploads, 'get_blob_client', side_effect=client):
            self.run_cleanup(apply=True)
        self.assertIn(f'{DOC}/p01.jpg', self.uploads.files)

    def test_limit_and_etag_prevent_excess_or_changed_payload_deletion(self):
        self.assertEqual(self.run_cleanup(apply=True, limit=1)['deleted'], 1)
        self.assertIn(f'plans/{PLAN}.json', self.results.files)
        # A concurrent write after its ETag is read is not deleted.
        original = self.results.delete_blob
        def changed(name, **kwargs):
            self.results.files[name] = b'new content'
            return original(name, **kwargs)
        with patch.object(self.results, 'delete_blob', side_effect=changed):
            counts = self.run_cleanup(apply=True)
        self.assertIn(f'plans/{PLAN}.json', self.results.files)
        self.assertGreater(counts['changed'], 0)

    def test_source_tombstone_prevents_writer_from_reviving_photos(self):
        self.run_cleanup(apply=True)
        root = Path(__file__).resolve().parents[2]
        plan = VisitPlan.model_validate_json((root / 'schema/examples/EX_NORMAL_001_v1_final_evidence_review.json').read_bytes())
        from server.schemas.visit_plan import PlanRetention
        plan.document.pages[0].masked_image_id = DOC + '_p01'
        plan.retention = PlanRetention(policy=POLICY, basis='event_date', anchor_date='2027-01-01', expires_at=FUTURE)
        with patch('server.services.blob._uploads_container', return_value=self.uploads):
            with self.assertRaises(OperationError):
                retain_sources(plan)
