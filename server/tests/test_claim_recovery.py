import json
import unittest
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import patch

from azure.core.exceptions import ServiceRequestError

import server.tests.test_offline_integration as integration
from server.services.operations import OperationError, now, stamp
from server.services.plan_repository import claim_plan_request


class ClaimRecoveryTests(unittest.TestCase):
    setUp = integration.OfflineIntegrationTests.setUp
    upload = integration.OfflineIntegrationTests.upload
    plan = integration.OfflineIntegrationTests.plan

    def operation_names(self, container):
        return [name for name in container.files if name.startswith('operations/')]

    def drop(self, container, prefix):
        for name in list(container.files):
            if name.startswith(prefix):
                del container.files[name]

    def post_image(self):
        return self.client.post('/api/documents', headers=self.headers, files=[
            ('files', ('synthetic.png', (integration.ROOT/'eval/fixtures/appointment_sample.png').read_bytes(), 'image/png'))])

    def test_plan_claim_deleted_completed_result_reused(self):
        doc = self.upload()
        first = self.plan(doc['document_id'])
        self.assertEqual(first.status_code, 200)
        self.drop(self.results, 'operations/')
        self.drop(self.results, 'requests/')
        again = self.plan(doc['document_id'])
        self.assertEqual(again.json(), first.json())
        self.assertEqual(self.completion.call_count, 1)

    def test_capacity_failure_before_call_can_retry(self):
        doc = self.upload()
        with patch('server.routers.plans._vision_slots.acquire', return_value=False):
            self.assertEqual(self.plan(doc['document_id']).status_code, 503)
        self.assertEqual(self.completion.call_count, 0)
        self.assertEqual(self.plan(doc['document_id']).status_code, 200)
        self.assertEqual(self.completion.call_count, 1)

    def test_plan_save_failure_restores_checkpoint_without_ai(self):
        doc = self.upload()
        with patch('server.routers.plans.save_plan', side_effect=ServiceRequestError('synthetic outage')):
            response = self.plan(doc['document_id'])
            self.assertEqual(response.status_code, 503)
        operation_id = response.json()['detail']['operation_id']
        status = self.client.get('/api/operations/'+operation_id, headers=self.headers)
        self.assertEqual(status.json()['state'], 'persisting')
        self.assertTrue(status.json()['retryable'])  # storage-only publication retry
        self.assertEqual(self.plan(doc['document_id']).status_code, 200)
        self.assertEqual(self.completion.call_count, 1)

    def test_result_deleted_checkpoint_restores_it(self):
        doc = self.upload()
        first = self.plan(doc['document_id'])
        self.drop(self.results, 'plans/')
        again = self.plan(doc['document_id'])
        self.assertEqual(again.json(), first.json())
        self.assertEqual(self.completion.call_count, 1)

    def test_all_payloads_deleted_returns_terminal_gone(self):
        doc = self.upload()
        self.assertEqual(self.plan(doc['document_id']).status_code, 200)
        self.drop(self.results, 'plans/')
        self.drop(self.results, 'staged-results/')
        for _ in range(2):
            response = self.plan(doc['document_id'])
            self.assertEqual(response.status_code, 410)
            self.assertFalse(response.json()['detail']['retryable'])
        self.assertEqual(self.completion.call_count, 1)

    def test_ocr_claim_deleted_existing_document_reused(self):
        first = self.upload()
        self.drop(self.uploads, 'operations/')
        self.drop(self.uploads, 'requests/')
        self.assertEqual(self.upload(), first)
        self.assertEqual(self.ocr.await_count, 1)

    def test_claim_and_results_deleted_history_prevents_paid_replay(self):
        doc = self.upload()
        self.plan(doc['document_id'])
        for prefix in ('operations/', 'requests/', 'plans/', 'staged-results/'):
            self.drop(self.results, prefix)
        response = self.plan(doc['document_id'])
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()['detail']['state'], 'uncertain')
        self.assertEqual(self.completion.call_count, 1)

    def test_ocr_claim_and_payload_deleted_history_prevents_replay(self):
        doc = self.upload()
        for prefix in ('operations/', 'requests/', 'staged-results/', doc['document_id']+'/'):
            self.drop(self.uploads, prefix)
        self.assertEqual(self.post_image().status_code, 422)
        self.assertEqual(self.ocr.await_count, 1)

    def test_stale_pre_call_claim_is_recoverable(self):
        doc = self.upload()
        old = claim_plan_request([doc['document_id']])
        name = old.name
        record = json.loads(self.results.files[name])
        record['lease_until'] = stamp(now()-timedelta(seconds=1))
        self.results.files[name] = json.dumps(record).encode()
        self.assertEqual(self.plan(doc['document_id']).status_code, 200)
        with self.assertRaises(OperationError):
            old.start()  # a worker whose lease was taken over is fenced out
        self.assertEqual(self.completion.call_count, 1)

    def test_stale_called_claim_becomes_terminal_unknown(self):
        doc = self.upload()
        claim = claim_plan_request([doc['document_id']])
        claim.start()
        record = json.loads(self.results.files[claim.name])
        record['lease_until'] = stamp(now()-timedelta(seconds=1))
        self.results.files[claim.name] = json.dumps(record).encode()
        for _ in range(2):
            self.assertEqual(self.plan(doc['document_id']).status_code, 422)
        self.completion.assert_not_called()

    def test_expired_result_is_not_resurrected_from_checkpoint(self):
        doc = self.upload()
        self.plan(doc['document_id'])
        name = self.operation_names(self.results)[0]
        record = json.loads(self.results.files[name])
        record['expires_at'] = stamp(now()-timedelta(seconds=1))
        self.results.files[name] = json.dumps(record).encode()
        self.assertEqual(self.plan(doc['document_id']).status_code, 410)
        self.assertEqual(self.completion.call_count, 1)

    def test_expired_index_blocks_get_and_images(self):
        from server.services.blob import load_upload
        doc = self.upload()
        plan = self.plan(doc['document_id']).json()
        for container, kind, result_id in [(self.uploads, 'ocr', doc['document_id']),
                                           (self.results, 'plan', plan['document_id'])]:
            name = f'result-index/{kind}/{result_id}.json'
            value = json.loads(container.files[name])
            value['expires_at'] = stamp(now()-timedelta(seconds=1))
            container.files[name] = json.dumps(value).encode()
        self.assertEqual(self.client.get('/api/documents/'+doc['document_id'], headers=self.headers).status_code, 410)
        self.assertEqual(self.client.get('/api/plans/'+plan['document_id'], headers=self.headers).status_code, 410)
        with self.assertRaises(OperationError):
            load_upload(doc['pages'][0]['image_ref'])

    def test_cached_plan_does_not_need_original_image(self):
        doc = self.upload()
        first = self.plan(doc['document_id'])
        del self.uploads.files[doc['pages'][0]['image_ref'].removeprefix('uploads/')]
        self.assertEqual(self.plan(doc['document_id']).json(), first.json())
        self.assertEqual(self.completion.call_count, 1)

    def test_checkpoint_expiry_survives_claim_deletion(self):
        doc = self.upload()
        self.plan(doc['document_id'])
        self.drop(self.results, 'operations/')
        self.drop(self.results, 'plans/')
        self.drop(self.results, 'result-index/')
        name = next(name for name in self.results.files if name.startswith('staged-results/'))
        value = json.loads(self.results.files[name])
        value['expires_at'] = stamp(now()-timedelta(seconds=1))
        self.results.files[name] = json.dumps(value).encode()
        self.assertEqual(self.plan(doc['document_id']).status_code, 410)
        self.assertEqual(self.completion.call_count, 1)

    def test_ocr_save_failure_recovers_without_layout_call(self):
        with patch('server.services.blob.save_document', side_effect=ServiceRequestError('synthetic outage')):
            self.assertEqual(self.post_image().status_code, 503)
        self.assertEqual(self.post_image().status_code, 200)
        self.assertEqual(self.ocr.await_count, 1)

    def test_pre_call_image_storage_failure_is_retryable(self):
        with patch('server.services.document_analysis.save_upload', side_effect=ServiceRequestError('synthetic outage')):
            self.assertEqual(self.post_image().status_code, 503)
        self.ocr.assert_not_called()
        self.assertEqual(self.post_image().status_code, 200)
        self.assertEqual(self.ocr.await_count, 1)

    def test_checkpoint_write_failure_is_terminal_not_paid_retry(self):
        doc = self.upload()
        original = self.results.upload_blob
        def write(**kwargs):
            if kwargs['name'].startswith('staged-results/'):
                raise ServiceRequestError('synthetic outage')
            return original(**kwargs)
        with patch.object(self.results, 'upload_blob', side_effect=write):
            self.assertEqual(self.plan(doc['document_id']).status_code, 503)
        self.assertEqual(self.plan(doc['document_id']).status_code, 422)
        self.assertEqual(self.completion.call_count, 1)

    def test_intent_write_failure_before_call_can_retry(self):
        doc = self.upload()
        original = self.results.upload_blob
        def write(**kwargs):
            if kwargs['name'].startswith('analysis-history/'):
                raise ServiceRequestError('synthetic intent outage')
            return original(**kwargs)
        with patch.object(self.results, 'upload_blob', side_effect=write):
            self.assertEqual(self.plan(doc['document_id']).status_code, 503)
        self.completion.assert_not_called()
        self.assertEqual(self.plan(doc['document_id']).status_code, 200)
        self.assertEqual(self.completion.call_count, 1)

    def test_checkpoint_written_before_metadata_failure_recovers_repeatedly(self):
        from server.services.operations import Claim
        doc = self.upload()
        original = Claim.transition
        def transition(claim, state, **kwargs):
            if state == 'persisting':
                raise ServiceRequestError('synthetic metadata outage')
            return original(claim, state, **kwargs)
        with patch.object(Claim, 'transition', transition):
            self.assertEqual(self.plan(doc['document_id']).status_code, 503)
        self.assertEqual(self.plan(doc['document_id']).status_code, 200)
        self.assertEqual(self.plan(doc['document_id']).status_code, 200)
        self.assertEqual(self.completion.call_count, 1)

    def test_status_is_authenticated_and_contains_no_payload(self):
        doc = self.upload()
        claim = claim_plan_request([doc['document_id']])
        self.assertEqual(self.client.get('/api/operations/'+claim.operation_id).status_code, 401)
        response = self.client.get('/api/operations/'+claim.operation_id, headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertIn('created_at', response.json())
        self.assertNotIn('owner', response.json())
        self.assertNotIn('payload', response.json())

    def test_simultaneous_requests_only_one_calls_provider(self):
        doc = self.upload()
        entered, release = threading.Event(), threading.Event()
        response = self.completion.return_value
        def provider(**_kwargs):
            entered.set()
            if not release.wait(5):
                raise RuntimeError('synthetic synchronization timeout')
            return response
        self.completion.side_effect = provider
        with ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(self.plan, doc['document_id'])
            try:
                self.assertTrue(entered.wait(5))
                self.assertEqual(self.plan(doc['document_id']).status_code, 409)
            finally:
                release.set()
            self.assertEqual(first.result(timeout=5).status_code, 200)
        self.assertEqual(self.completion.call_count, 1)

    def test_unknown_journal_state_never_authorizes_ai(self):
        doc = self.upload()
        claim = claim_plan_request([doc['document_id']])
        value = json.loads(self.results.files[claim.name])
        value['state'] = 'unrecognized_failure'
        self.results.files[claim.name] = json.dumps(value).encode()
        self.assertEqual(self.plan(doc['document_id']).status_code, 422)
        self.completion.assert_not_called()

    def test_concurrent_old_intent_cannot_be_treated_as_fresh(self):
        doc = self.upload()
        claim = claim_plan_request([doc['document_id']])
        self.results.files[f'analysis-history/{claim.operation_id}.json'] = json.dumps({
            'operation_id': claim.operation_id, 'result_id': claim.result_id,
            'owner': 'another-worker', 'created_at': stamp(),
        }).encode()
        with self.assertRaises(OperationError):
            claim.start()
        self.completion.assert_not_called()

    def test_loss_of_every_record_is_explicitly_outside_guarantee(self):
        doc = self.upload()
        self.plan(doc['document_id'])
        self.results.files.clear()  # includes independent billing-intent history
        self.assertEqual(self.plan(doc['document_id']).status_code, 200)
        self.assertEqual(self.completion.call_count, 2)
