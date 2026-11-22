import asyncio
import copy
import json
import os
import secrets
import unittest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from azure.core.exceptions import HttpResponseError, ResourceNotFoundError, ServiceRequestError
from fastapi.testclient import TestClient
from PIL import Image

from server.main import create_app
from server.services.blob import load_document


ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / 'eval/fixtures/appointment_sample.layout.json'


class MemoryContainer:
    def __init__(self):
        self.files = {}

    def upload_blob(self, *, name, data, overwrite, content_settings):
        if not overwrite and name in self.files:
            raise AssertionError('Duplicate storage write')
        self.files[name] = data

    def download_blob(self, name):
        if name not in self.files:
            raise ResourceNotFoundError('not found')
        data = self.files[name]

        class Download:
            def readall(self):
                return data

        return Download()


class DocumentAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads(FIXTURE.read_text(encoding='utf-8'))
        output = BytesIO()
        Image.new('RGB', (1200, 1600), 'white').save(output, format='JPEG')
        self.image = output.getvalue()
        self.key = secrets.token_urlsafe(24)
        self.enterContext(patch.dict(os.environ, {
            'API_KEY': self.key, 'DI_KEY': 'test-only',
            'DI_ENDPOINT': 'https://example.cognitiveservices.azure.com/',
        }))
        self.container = MemoryContainer()
        self.enterContext(patch('server.services.blob._uploads_container', return_value=self.container))
        self.analyze = self.enterContext(patch(
            'server.services.document_analysis.analyze_layout', new_callable=AsyncMock,
            return_value=self.raw,
        ))
        self.client = self.enterContext(TestClient(create_app(), raise_server_exceptions=False))
        self.headers = {'X-API-Key': self.key}

    def post(self, count=1):
        return self.client.post('/api/documents', headers=self.headers, files=[
            ('files', (f'page{number}.jpg', self.image, 'image/jpeg')) for number in range(count)
        ])

    def test_sample_round_trip_keeps_text_positions_and_stored_pixels(self):
        response = self.post()
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        page = result['pages'][0]
        prepared = page['ocr_input']
        self.assertEqual(prepared['ocr']['text'], self.raw['content'])
        self.assertEqual(len(prepared['evidence']), 8)
        self.assertEqual(prepared['evidence'][0]['bbox'], [0.05, 0.040625, 0.494167, 0.07125])
        self.assertEqual(prepared['image']['ref'], page['image_ref'])
        self.assertEqual(prepared['field_extraction']['status'], 'not_run')
        stored_image = self.container.files[page['image_ref'].removeprefix('uploads/')]
        self.assertEqual(self.analyze.call_args.args[0], stored_image)
        self.assertEqual(load_document(result['document_id']), result)
        read = self.client.get('/api/documents/' + result['document_id'], headers=self.headers)
        self.assertEqual(read.json(), result)
        self.assertEqual(self.analyze.await_count, 1)

    def test_identical_pages_have_distinct_evidence_ids_and_correct_page_numbers(self):
        result = self.post(2).json()
        first, second = [page['ocr_input'] for page in result['pages']]
        self.assertTrue({e['id'] for e in first['evidence']}.isdisjoint(e['id'] for e in second['evidence']))
        self.assertEqual(second['image']['page'], 2)
        self.assertTrue(all(e['page'] == 2 for e in second['evidence']))

    def test_failed_page_preserves_other_page_and_sanitizes_error(self):
        self.analyze.side_effect = [self.raw, HttpResponseError('secret-key-and-document')]
        response = self.post(2)
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result['processing_status'], 'partial')
        self.assertTrue(result['needs_review'])
        self.assertIsNotNone(result['pages'][0]['ocr_input'])
        self.assertIsNone(result['pages'][1]['ocr_input'])
        self.assertEqual(result['pages'][1]['error']['code'], 'ocr_failed')
        self.assertNotIn('secret-key-and-document', response.text)

    def test_all_failed_returns_502_and_result_can_be_retrieved(self):
        self.analyze.side_effect = ServiceRequestError('private-endpoint')
        response = self.post()
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()['error_code'], 'ocr_failed')
        result = load_document(response.json()['detail']['document_id'])
        self.assertEqual(result['processing_status'], 'failed')
        self.assertNotIn('private-endpoint', response.text)

    def test_failure_logs_metadata_and_stores_actionable_error(self):
        request_id = '01234567-89ab-cdef-0123-456789abcdef'
        error = HttpResponseError('private-document-and-key')
        error.status_code = 429
        error.error = SimpleNamespace(code='RateLimitExceeded')
        error.response = SimpleNamespace(headers={'apim-request-id': request_id})
        self.analyze.side_effect = error
        with self.assertLogs('server.services.document_analysis', level='WARNING') as captured:
            response = self.post()
        result = load_document(response.json()['detail']['document_id'])
        self.assertEqual(response.status_code, 502)
        self.assertEqual(result['pages'][0]['error']['code'], 'ocr_throttled')
        log = '\n'.join(captured.output)
        self.assertIn('http_status=429', log)
        self.assertIn('azure_code=RateLimitExceeded', log)
        self.assertIn(request_id, log)
        self.assertIn(result['document_id'], log)
        self.assertNotIn('private-document-and-key', log + json.dumps(result))

    def test_mismatched_image_dimensions_are_rejected(self):
        self.analyze.return_value = copy.deepcopy(self.raw)
        self.analyze.return_value['pages'][0]['width'] = 1300
        response = self.post()
        self.assertEqual(response.status_code, 502)
        result = load_document(response.json()['detail']['document_id'])
        self.assertEqual(result['pages'][0]['error']['code'], 'invalid_ocr_result')

    def test_empty_text_is_flagged_for_review(self):
        self.analyze.return_value = {
            'modelId': 'prebuilt-layout', 'content': '',
            'pages': [{'pageNumber': 1, 'width': 1200, 'height': 1600, 'unit': 'pixel'}],
        }
        response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['needs_review'])
        codes = [w['code'] for w in response.json()['pages'][0]['ocr_input']['warnings']]
        self.assertIn('no_text_recognized', codes)

    def test_partial_conversion_stays_partial(self):
        self.analyze.return_value = json.loads(
            (ROOT / 'eval/fixtures/appointment_sample.review.synthetic.layout.json').read_text(encoding='utf-8')
        )
        response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['processing_status'], 'partial')
        self.assertTrue(response.json()['pages'][0]['ocr_input']['quality']['needs_review'])

    def test_timeout_preserves_completed_page_and_cancels_pending_call(self):
        cancelled = []
        calls = 0

        async def read(_data):
            nonlocal calls
            calls += 1
            if calls == 1:
                return self.raw
            try:
                await asyncio.sleep(30)
            finally:
                cancelled.append(True)

        self.analyze.side_effect = read
        with patch('server.services.document_analysis.OCR_TIMEOUT_SECONDS', 0.05):
            response = self.post(2)
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result['processing_status'], 'partial')
        self.assertEqual(result['pages'][1]['error']['code'], 'ocr_timeout')
        self.assertEqual(cancelled, [True])

    def test_all_timed_out_returns_504(self):
        async def read(_data):
            await asyncio.sleep(30)

        self.analyze.side_effect = read
        with patch('server.services.document_analysis.OCR_TIMEOUT_SECONDS', 0.01):
            response = self.post()
        self.assertEqual(response.status_code, 504)

    def test_concurrent_pages_remain_in_upload_order(self):
        active = 0
        peak = 0
        started = 0

        async def read(_data):
            nonlocal active, peak, started
            started += 1
            number = started
            active += 1
            peak = max(peak, active)
            try:
                await asyncio.sleep(0.02 if number == 1 else 0.001)
                raw = copy.deepcopy(self.raw)
                raw['content'] = f'page-{number}'
                return raw
            finally:
                active -= 1

        self.analyze.side_effect = read
        response = self.post(4)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(peak, 2)
        self.assertEqual([page['ocr_input']['ocr']['text'] for page in response.json()['pages']],
                         ['page-1', 'page-2', 'page-3', 'page-4'])

    def test_missing_ocr_configuration_does_not_upload(self):
        with patch.dict(os.environ, {'DI_KEY': ''}):
            response = self.post()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.container.files, {})
        self.analyze.assert_not_called()

    def test_storage_failure_does_not_call_ocr(self):
        with patch.object(self.container, 'upload_blob', side_effect=ServiceRequestError('private-connection')):
            response = self.post()
        self.assertEqual(response.status_code, 503)
        self.analyze.assert_not_called()
        self.assertNotIn('private-connection', response.text)

    def test_result_storage_failure_is_not_reported_as_success(self):
        with patch('server.services.document_analysis.save_document', side_effect=ServiceRequestError('private')):
            response = self.post()
        self.assertEqual(response.status_code, 503)

    def test_result_requires_authentication_and_rejects_unknown_or_invalid_ids(self):
        result = self.post().json()
        response = self.client.get('/api/documents/' + result['document_id'])
        self.assertEqual(response.status_code, 401)
        for document_id in ('invalid', '00000000-0000-0000-0000-000000000000'):
            response = self.client.get('/api/documents/' + document_id, headers=self.headers)
            self.assertEqual(response.status_code, 404)

    def test_invalid_later_file_prevents_all_storage_and_ocr_calls(self):
        response = self.client.post('/api/documents', headers=self.headers, files=[
            ('files', ('first.jpg', self.image, 'image/jpeg')),
            ('files', ('second.jpg', b'not-an-image', 'image/jpeg')),
        ])
        self.assertEqual(response.status_code, 415)
        self.assertEqual(self.container.files, {})
        self.analyze.assert_not_called()

    def test_exif_orientation_is_applied_before_storage_and_ocr(self):
        image = Image.new('RGB', (1600, 1200), 'white')
        exif = Image.Exif()
        exif[274] = 6
        output = BytesIO()
        image.save(output, format='JPEG', exif=exif)
        self.image = output.getvalue()
        response = self.post()
        self.assertEqual(response.status_code, 200, response.text)
        with Image.open(BytesIO(self.analyze.call_args.args[0])) as uploaded:
            self.assertEqual(uploaded.size, (1200, 1600))
            self.assertNotIn(274, uploaded.getexif())


if __name__ == '__main__':
    unittest.main()
