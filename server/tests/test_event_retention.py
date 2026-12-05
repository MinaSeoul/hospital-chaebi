"""Date boundaries, immutable recovery, and source-image lifetime (no Azure)."""
import copy
import json
import os
import unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from azure.core.exceptions import ServiceRequestError

from server.schemas.visit_plan import VisitPlan
from server.services import operations, retention
from server.services.blob import claim_document_request, load_upload, publish_document, save_upload
from server.services.plan_repository import get_plan
from server.routers.plans import create_plan, CreatePlanRequest
from server.tests import test_plans as fixtures
from server.tests.storage_fakes import MemoryContainer

ROOT = Path(__file__).resolve().parents[2]


class RetentionRulesTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {'EVENT_RETENTION_ENABLED': 'true'}))
        self.registered = datetime(2026, 12, 5, 3, tzinfo=timezone.utc)
        self.plan = VisitPlan.model_validate_json((ROOT / 'schema/examples/EX_NORMAL_001_v1_final_evidence_review.json').read_bytes())

    def dated(self, value, **changes):
        event = self.plan.events[0].model_copy(deep=True)
        event.fields.date.value = value
        event.fields.date.status = 'extracted'
        event.fields.date.needs_review = False
        event.fields.date.review_reason = None
        for key, val in changes.items():
            setattr(event.fields.date, key, val)
        return event

    def test_latest_date_includes_thirty_full_days_after_event_kst(self):
        self.plan.events = [self.dated('2026-12-20'), self.dated('2027-01-10')]
        result = retention.for_plan(self.plan, self.registered)
        self.assertEqual(result.anchor_date, '2027-01-10')
        self.assertEqual(result.expires_at, '2027-02-09T15:00:00+00:00')

    def test_invalid_ambiguous_missing_or_old_dates_use_registration(self):
        for events in [[], [self.dated('2027-02-30')], [self.dated('01-10')],
                       [self.dated('2027-01-10', needs_review=True)],
                       [self.dated('2027-01-10', status='ambiguous')],
                       [self.dated('2027-01-10', review_reason='conflict')],
                       [self.dated('2020-01-01')], [self.dated('9999-12-31')]]:
            with self.subTest(events=events):
                self.plan.events = events
                result = retention.for_plan(self.plan, self.registered)
                self.assertEqual(result.basis, 'registration')
                self.assertEqual(result.expires_at, '2027-01-04T03:00:00+00:00')

    def test_gate_defaults_off_and_unknown_event_kind_still_uses_valid_date(self):
        with patch.dict(os.environ, {'EVENT_RETENTION_ENABLED': 'false'}):
            self.assertIsNone(retention.for_plan(self.plan, self.registered))
        event = self.dated('2028-02-29')
        event.kind = 'surgery'
        self.plan.events = [event]
        self.assertEqual(retention.for_plan(self.plan, self.registered).anchor_date, '2028-02-29')


class EventRetentionIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            'EVENT_RETENTION_ENABLED': 'true', 'AZURE_OPENAI_DEPLOYMENT': 'synthetic-retention',
            'AZURE_OPENAI_ENDPOINT': 'https://example.invalid/',
        }))
        self.uploads, self.results = MemoryContainer(), MemoryContainer()
        self.enterContext(patch('server.services.blob._uploads_container', return_value=self.uploads))
        self.enterContext(patch('server.services.plan_repository._results_container', return_value=self.results))
        self.enterContext(patch('server.routers.plans.create_client'))
        # Real router, builder, repositories and journal; only AI is mocked.
        self.completion = self.enterContext(patch('server.routers.plans.interpret_document',
            side_effect=lambda doc, _client: fixtures.result(doc, fixtures.model_output())))
        self.clock = datetime(2026, 10, 1, tzinfo=timezone.utc)
        self.enterContext(patch('server.services.operations.now', side_effect=lambda: self.clock))

    def upload(self):
        data = b'\xff\xd8\xffsynthetic'
        claim = claim_document_request([(data, 100, 100)], None)
        document_id, cached = claim
        if cached is not None:
            return cached
        claim.start()
        doc = fixtures.document(document_id)
        image_ref = save_upload(document_id, 1, data, 'image/jpeg')
        doc.pages[0].ocr_input['image'] = {'file_id': doc.pages[0].file_id, 'page': 1, 'ref': image_ref}
        result = {'document_id': document_id, 'processing_status': 'succeeded', 'pages': [{
            'page': 1, 'file_id': doc.pages[0].file_id, 'image_ref': image_ref,
            'ocr_input': doc.pages[0].ocr_input, 'processing_status': 'succeeded', 'error': None}]}
        publish_document(claim, result)
        return result

    def plan(self, document_id):
        return create_plan(CreatePlanRequest(document_ids=[document_id]), device_hash=None)

    def test_event_expiry_reaches_post_get_journal_source_image_and_replay(self):
        doc = self.upload()
        response = self.plan(doc['document_id'])
        plan = response.model_dump(mode='json', exclude_unset=True)
        self.assertEqual(plan['retention']['anchor_date'], '2026-11-25')
        expiry = datetime.fromisoformat(plan['retention']['expires_at'])
        operation = next(json.loads(data) for name, data in self.results.files.items() if name.startswith('operations/'))
        self.assertEqual(operation['expires_at'], plan['retention']['expires_at'])
        self.clock += timedelta(days=40)
        self.assertEqual(self.plan(doc['document_id']).model_dump(mode='json', exclude_unset=True), plan)
        self.assertEqual(self.upload()['document_id'], doc['document_id'])
        self.assertTrue(load_upload(doc['pages'][0]['image_ref']))
        source_operation = next(json.loads(data) for name, data in self.uploads.files.items() if name.startswith('operations/'))
        status = operations.get_status(source_operation['operation_id'])
        self.assertEqual(status['state'], 'completed')
        self.assertEqual(status['expires_at'], plan['retention']['expires_at'])
        self.assertEqual(get_plan(plan['document_id']).model_dump(mode='json', exclude_unset=True), plan)
        self.clock = expiry
        with self.assertRaises(operations.OperationError) as error:
            load_upload(doc['pages'][0]['image_ref'])
        self.assertEqual(error.exception.status_code, 410)
        with self.assertRaises(operations.OperationError) as error:
            get_plan(plan['document_id'])
        self.assertEqual(error.exception.status_code, 410)
        self.assertEqual(self.completion.call_count, 1)

    def test_publication_failure_recovers_fixed_expiry_without_ai(self):
        doc = self.upload()
        with patch('server.routers.plans.save_plan', side_effect=ServiceRequestError('synthetic')):
            with self.assertRaises(operations.OperationError) as error:
                self.plan(doc['document_id'])
        self.assertEqual(error.exception.status_code, 503)
        staged = next(json.loads(data) for name, data in self.results.files.items() if name.startswith('staged-results/'))
        self.clock += timedelta(days=1)
        response = self.plan(doc['document_id'])
        self.assertEqual(response.retention.expires_at, staged['expires_at'])
        self.assertEqual(self.completion.call_count, 1)

    def test_shared_source_extension_never_shortens_and_cas_retries(self):
        doc = self.upload()
        plan = self.plan(doc['document_id'])
        name = f"retention/ocr/{doc['document_id']}.json"
        original = self.uploads.files[name]
        earlier = copy.deepcopy(plan)
        earlier.retention.expires_at = (self.clock + timedelta(days=31)).isoformat()
        retention.retain_sources(earlier)
        self.assertEqual(self.uploads.files[name], original)
        plan.retention.expires_at = (self.clock + timedelta(days=200)).isoformat()
        from azure.core.exceptions import ResourceModifiedError
        write = operations._write
        attempts = []
        def contended(container, path, value, etag=None):
            if path == name:
                attempts.append(1)
                if len(attempts) == 1:
                    raise ResourceModifiedError('synthetic stale ETag')
            return write(container, path, value, etag)
        with patch('server.services.operations._write', side_effect=contended):
            retention.retain_sources(plan)
        self.assertEqual(len(attempts), 2)
        self.assertEqual(json.loads(self.uploads.files[name])['expires_at'], plan.retention.expires_at)

    def test_disabled_policy_keeps_legacy_response(self):
        doc = self.upload()
        with patch.dict(os.environ, {'EVENT_RETENTION_ENABLED': 'false'}):
            plan = self.plan(doc['document_id'])
        self.assertNotIn('retention', plan.model_dump(exclude_unset=True))
        self.assertFalse(any(name.startswith('retention/') for name in self.uploads.files))

    def test_expired_source_cannot_be_resurrected_by_a_later_plan(self):
        doc = self.upload()
        plan = self.plan(doc['document_id'])
        self.clock = datetime.fromisoformat(plan.retention.expires_at)
        plan.retention.expires_at = (self.clock + timedelta(days=100)).isoformat()
        with self.assertRaises(operations.OperationError) as error:
            retention.retain_sources(plan)
        self.assertEqual(error.exception.status_code, 410)


