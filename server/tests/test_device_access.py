"""Ownership and recovery checks through the real API with in-memory Azure boundaries."""
import hashlib
import json
import os
from datetime import timedelta
from unittest import TestCase
from unittest.mock import patch

from fastapi import HTTPException

from server.services import blob
from server.services.device_access import current_device_hash, bind_result_owner, check_result_access
from server.services.operations import now, stamp
from server.tests.storage_fakes import MemoryContainer
from server.tests import test_offline_integration as integration


TOKEN_A = 'synthetic-device-a-0123456789abcdef'
TOKEN_B = 'synthetic-device-b-0123456789abcdef'


class DeviceApiTests(TestCase):
    def setUp(self):
        integration.OfflineIntegrationTests.setUp(self)
        self.enterContext(patch.dict(os.environ, {'REQUIRE_DEVICE_TOKEN': 'false'}))
        self.headers_a = self.headers | {'X-Device-Token': TOKEN_A}
        self.headers_b = self.headers | {'X-Device-Token': TOKEN_B}

    def upload(self, headers=None):
        response = self.client.post('/api/documents', headers=headers or self.headers_a,
            files=[('files', ('synthetic.png', (integration.ROOT/'eval/fixtures/appointment_sample.png').read_bytes(), 'image/png'))])
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()['document_id']

    def plan(self, ids, headers=None):
        return self.client.post('/api/plans', headers=headers or self.headers_a,
                                json={'document_ids': ids})

    def test_device_scoped_ids_and_same_device_reuse(self):
        first = self.upload()
        self.assertEqual(self.upload(), first)
        self.assertNotEqual(self.upload(self.headers_b), first)
        legacy = self.upload(self.headers)
        self.assertNotEqual(legacy, first)
        self.assertEqual(self.upload(self.headers), legacy)
        self.assertEqual(self.ocr.await_count, 3)

    def test_document_and_image_reads_require_owner_even_when_optional(self):
        doc = self.upload()
        for path in [f'/api/documents/{doc}', f'/api/documents/{doc}/pages/1/image']:
            self.assertEqual(self.client.get(path, headers=self.headers_a).status_code, 200)
            for headers in [self.headers_b, self.headers]:
                denied = self.client.get(path, headers=headers)
                self.assertEqual(denied.status_code, 404)
                self.assertEqual(denied.json()['detail'], None)
        image = self.client.get(f'/api/documents/{doc}/pages/1/image', headers=self.headers_a)
        self.assertTrue(image.content.startswith(b'\xff\xd8'))
        self.assertEqual(image.headers['cache-control'], 'private, no-store')
        self.assertEqual(self.client.get(f'/api/documents/{doc}/pages/2/image', headers=self.headers_a).status_code, 404)

    def test_missing_and_foreign_resources_have_identical_not_found_bodies(self):
        doc = self.upload()
        plan = self.plan([doc]).json()['document_id']
        absent = '00000000-0000-4000-8000-000000000000'
        for existing, missing in [
            (f'/api/documents/{doc}', f'/api/documents/{absent}'),
            (f'/api/documents/{doc}/pages/1/image', f'/api/documents/{absent}/pages/1/image'),
            (f'/api/plans/{plan}', f'/api/plans/{absent}'),
        ]:
            denied = self.client.get(existing, headers=self.headers_b)
            unknown = self.client.get(missing, headers=self.headers_b)
            self.assertEqual(denied.status_code, 404)
            self.assertEqual(denied.json(), unknown.json())
            if existing.endswith('/image'):
                for key in ('cache-control', 'x-content-type-options'):
                    self.assertEqual(denied.headers[key], unknown.headers[key])
        for container, kind in [(self.uploads, 'ocr'), (self.results, 'plan')]:
            name = next(n for n in container.files if n.startswith('operations/'))
            existing = '/api/operations/' + name.split('/')[-1].removesuffix('.json')
            missing = f'/api/operations/{kind}_' + '0' * 64
            self.assertEqual(self.client.get(existing, headers=self.headers_b).json(),
                self.client.get(missing, headers=self.headers_b).json() | {
                    'detail': {'operation_id': existing.split('/')[-1], 'state': 'unknown', 'retryable': False}})

    def test_foreign_input_rejected_before_any_plan_claim_or_vision(self):
        own, foreign = self.upload(), self.upload(self.headers_b)
        for ids, headers in [([foreign], self.headers_a), ([own, foreign], self.headers_a),
                             ([own], self.headers)]:
            with patch('server.routers.plans.claim_plan_request') as claim:
                self.assertEqual(self.plan(ids, headers).status_code, 404)
                claim.assert_not_called()
        self.completion.assert_not_called()

    def test_owned_plan_and_operation_reads_and_cached_replay(self):
        doc = self.upload()
        response = self.plan([doc])
        self.assertEqual(response.status_code, 200, response.text)
        plan_id = response.json()['document_id']
        for container in [self.uploads, self.results]:
            for name in list(container.files):
                if name.startswith('operations/'):
                    path = '/api/operations/' + name.removeprefix('operations/').removesuffix('.json')
                    self.assertEqual(self.client.get(path, headers=self.headers_a).status_code, 200)
                    for headers in [self.headers_b, self.headers]:
                        self.assertEqual(self.client.get(path, headers=headers).status_code, 404)
        for headers in [self.headers_b, self.headers]:
            self.assertEqual(self.client.get(f'/api/plans/{plan_id}', headers=headers).status_code, 404)
        self.assertEqual(self.client.get(f'/api/plans/{plan_id}', headers=self.headers_a).status_code, 200)
        self.assertEqual(self.plan([doc]).json(), response.json())
        self.assertEqual(self.completion.call_count, 1)
        for value in [response.text, self.client.get(f'/api/documents/{doc}', headers=self.headers_a).text]:
            self.assertNotIn(TOKEN_A, value)
            self.assertNotIn(hashlib.sha256(TOKEN_A.encode()).hexdigest(), value)
        for container in [self.uploads, self.results]:
            for name, value in container.files.items():
                self.assertNotIn(TOKEN_A.encode(), value, name)
                if name.startswith('result-index/device-owners/'):
                    self.assertNotIn(name, container.tags)

    def test_required_flag_and_legacy_transition(self):
        legacy = self.upload(self.headers)
        self.assertEqual(self.client.get(f'/api/documents/{legacy}', headers=self.headers_a).status_code, 200)
        # A token cannot adopt an unowned legacy document to create a private plan.
        self.assertEqual(self.plan([legacy]).status_code, 404)
        with patch.dict(os.environ, {'REQUIRE_DEVICE_TOKEN': 'true'}):
            self.assertEqual(self.client.get('/health').status_code, 200)
            self.assertEqual(self.client.get(f'/api/documents/{legacy}', headers=self.headers).status_code, 401)
            self.assertEqual(self.client.get(f'/api/documents/{legacy}', headers=self.headers_a).status_code, 404)
            doc = self.upload()
            self.assertEqual(self.client.get(f'/api/documents/{doc}', headers=self.headers_a).status_code, 200)
            self.assertEqual(self.plan([doc]).status_code, 200)

    def test_invalid_token_rejected_without_echo_or_ai(self):
        for token in ['', 'a' * 31, 'a' * 129, 'bad token ' * 4, 'x' * 31 + '!']:
            response = self.client.post('/api/plans', headers=self.headers | {'X-Device-Token': token},
                                        json={'document_ids': ['unknown']})
            self.assertEqual(response.status_code, 400)
            if token:
                self.assertNotIn(token, response.text)
        self.ocr.assert_not_awaited()
        self.completion.assert_not_called()

    def test_cors_allows_device_header_without_authentication(self):
        from server.main import create_app
        from fastapi.testclient import TestClient
        with patch.dict(os.environ, {'CORS_ORIGINS': 'http://localhost:8081',
                                    'REQUIRE_DEVICE_TOKEN': 'true'}), TestClient(create_app()) as client:
            response = client.options('/api/plans', headers={
                'Origin': 'http://localhost:8081', 'Access-Control-Request-Method': 'POST',
                'Access-Control-Request-Headers': 'X-API-Key, X-Device-Token, Content-Type',
            })
        self.assertEqual(response.status_code, 200)
        self.assertIn('x-device-token', response.headers['access-control-allow-headers'].lower())

    def test_success_and_access_denial_logs_do_not_contain_token_or_hash(self):
        with self.assertLogs(level='INFO') as logs:
            doc = self.upload()
            self.assertEqual(self.plan([doc]).status_code, 200)
            self.assertEqual(self.plan([doc], self.headers_b).status_code, 404)
        text = '\n'.join(logs.output)
        for token in [TOKEN_A, TOKEN_B]:
            self.assertNotIn(token, text)
            self.assertNotIn(hashlib.sha256(token.encode()).hexdigest(), text)

    def test_expired_image_hides_expiration_from_other_device(self):
        doc = self.upload()
        index_name = f'result-index/ocr/{doc}.json'
        index = json.loads(self.uploads.files[index_name])
        index['expires_at'] = stamp(now() - timedelta(seconds=1))
        self.uploads.files[index_name] = json.dumps(index).encode()
        path = f'/api/documents/{doc}/pages/1/image'
        self.assertEqual(self.client.get(path, headers=self.headers_a).status_code, 410)
        self.assertEqual(self.client.get(path, headers=self.headers_b).status_code, 404)

    def test_owner_can_resume_storage_failure_without_vision_replay(self):
        from azure.core.exceptions import ServiceRequestError
        doc = self.upload()
        with patch('server.routers.plans.save_plan', side_effect=ServiceRequestError('synthetic outage')):
            response = self.plan([doc])
        self.assertEqual(response.status_code, 503)
        operation_id = response.json()['detail']['operation_id']
        path = '/api/operations/' + operation_id
        self.assertEqual(self.client.get(path, headers=self.headers_b).status_code, 404)
        self.assertEqual(self.client.get(path, headers=self.headers_a).json()['state'], 'persisting')
        self.assertEqual(self.plan([doc]).status_code, 200)
        self.assertEqual(self.completion.call_count, 1)

    def test_link_comparison_checks_owner_and_expiry_before_ai_or_cache(self):
        from server.schemas.preparation_links import LinkResponse
        doc = self.upload()
        plan_id = self.plan([doc]).json()['document_id']
        path = f'/api/plans/{plan_id}/links'
        payload = {'today': '2026-12-01', 'candidates': []}
        result = LinkResponse(plan_id=plan_id, fingerprint='synthetic', decisions=[])
        with patch('server.routers.plans.cached_match', return_value=result) as match:
            self.assertEqual(self.client.post(path, headers=self.headers_a, json=payload).status_code, 200)
            match.reset_mock()
            for headers in (self.headers_b, self.headers):
                self.assertEqual(self.client.post(path, headers=headers, json=payload).status_code, 404)
            name = f'result-index/plan/{plan_id}.json'
            index = json.loads(self.results.files[name])
            index['expires_at'] = stamp(now() - timedelta(seconds=1))
            self.results.files[name] = json.dumps(index).encode()
            self.assertEqual(self.client.post(path, headers=self.headers_a, json=payload).status_code, 410)
            self.assertEqual(self.client.post(path, headers=self.headers_b, json=payload).status_code, 404)
            match.assert_not_called()

    def test_multiple_page_images_keep_owner_and_exact_page_mapping(self):
        sample = (integration.ROOT/'eval/fixtures/appointment_sample.png').read_bytes()
        response = self.client.post('/api/documents', headers=self.headers_a, files=[
            ('files', ('one.png', sample, 'image/png')),
            ('files', ('two.png', sample, 'image/png')),
        ])
        self.assertEqual(response.status_code, 200)
        document = response.json()
        for page in document['pages']:
            path = f"/api/documents/{document['document_id']}/pages/{page['page']}/image"
            image = self.client.get(path, headers=self.headers_a)
            self.assertEqual(image.status_code, 200)
            self.assertEqual(image.content, self.uploads.files[page['image_ref'].removeprefix('uploads/')])
            self.assertEqual(page['file_id'], f"{document['document_id']}_p{page['page']:02d}")
            self.assertEqual(image.headers['x-content-type-options'], 'nosniff')
            self.assertEqual(self.client.get(path, headers=self.headers_b).status_code, 404)
        self.assertEqual(self.ocr.await_count, 2)

    def test_ocr_persistence_retry_keeps_owner_without_repeating_recognition(self):
        from azure.core.exceptions import ServiceRequestError
        def post():
            return self.client.post('/api/documents', headers=self.headers_a, files=[
                ('files', ('synthetic.png', (integration.ROOT/'eval/fixtures/appointment_sample.png').read_bytes(), 'image/png'))])
        with patch('server.services.blob.save_document', side_effect=ServiceRequestError('synthetic outage')):
            first = post()
        self.assertEqual(first.status_code, 503)
        operation = first.json()['detail']['operation_id']
        self.assertEqual(self.client.get('/api/operations/' + operation, headers=self.headers_b).status_code, 404)
        self.assertEqual(self.client.get('/api/operations/' + operation, headers=self.headers_a).json()['state'], 'persisting')
        restored = post()
        self.assertEqual(restored.status_code, 200)
        self.assertEqual(self.ocr.await_count, 1)
        path = f"/api/documents/{restored.json()['document_id']}/pages/1/image"
        self.assertEqual(self.client.get(path, headers=self.headers_a).status_code, 200)
        self.assertEqual(self.client.get(path, headers=self.headers_b).status_code, 404)


class DeviceStorageTests(TestCase):
    def test_legacy_digest_is_unchanged_and_owner_is_immutable(self):
        container = MemoryContainer()
        with patch.dict(os.environ, {'DI_ENDPOINT': 'https://example.invalid/', 'REQUIRE_DEVICE_TOKEN': 'false'}), \
                patch('server.services.blob._uploads_container', return_value=container):
            images = [(b'synthetic-image', 10, 20)]
            legacy = blob.claim_document_request(images, None)
            digest = hashlib.sha256(json.dumps({'type': None, 'endpoint': 'https://example.invalid/',
                'policy': 'layout-prebuilt-2024-11-30-v1'}, sort_keys=True).encode())
            digest.update(b'15:10:20:')
            digest.update(b'synthetic-image')
            self.assertEqual(legacy.operation_id, 'ocr_' + digest.hexdigest())
            owner = current_device_hash(TOKEN_A)
            owned = blob.claim_document_request(images, None, owner)
            self.assertNotEqual(legacy.result_id, owned.result_id)
            with self.assertRaises(HTTPException):
                bind_result_owner(container, 'ocr', owned.result_id, current_device_hash(TOKEN_B))
            check_result_access(container, 'ocr', owned.result_id, owner)
