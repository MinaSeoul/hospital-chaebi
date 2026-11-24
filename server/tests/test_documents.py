import json
import os
import secrets
import unittest
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4
from server.tests.storage_fakes import UnitClaim
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from server.main import create_app
from server.services.blob import RETENTION_TAGS, load_upload, save_document, save_upload


def image_bytes(format_name: str = 'JPEG', size: tuple[int, int] = (24, 16)) -> bytes:
    output = BytesIO()
    Image.new('RGB', size, 'white').save(output, format=format_name)
    return output.getvalue()


class DocumentApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.key = secrets.token_urlsafe(24)
        self.environment = patch.dict(os.environ, {
            'API_KEY': self.key, 'BLOB_CONNECTION_STRING': '',
            'DI_ENDPOINT': 'https://example.cognitiveservices.azure.com/', 'DI_KEY': 'test-only',
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.client = TestClient(create_app(), raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        self.headers = {'X-API-Key': self.key}
        self.enterContext(patch('server.routers.documents.claim_document_request', return_value=UnitClaim(str(uuid4()))))

    def assert_error(self, response, status: int, code: str) -> None:
        self.assertEqual(response.status_code, status)
        self.assertEqual(response.json()['error_code'], code)
        self.assertIsInstance(response.json()['message'], str)
        self.assertEqual(set(response.json()), {'error_code', 'message', 'detail'})

    @patch('server.services.blob.save_document')
    @patch('server.services.document_analysis.analyze_layout')
    @patch('server.services.document_analysis.save_upload')
    def test_uploads_pages_in_order(self, save_upload_mock, analyze_mock, save_document_mock) -> None:
        save_upload_mock.side_effect = lambda document_id, page, _data, _content_type: (
            f'uploads/{document_id}/p{page:02d}.jpg'
        )
        fixture = Path(__file__).resolve().parents[2] / 'eval/fixtures/appointment_sample.layout.json'
        analyze_mock.return_value = json.loads(fixture.read_text(encoding='utf-8'))
        response = self.client.post(
            '/api/documents',
            headers=self.headers,
            data={'document_type': 'appointment'},
            files=[
                ('files', ('first.png', image_bytes('PNG', (1200, 1600)), 'image/png')),
                ('files', ('second.jpg', image_bytes('JPEG', (1200, 1600)), 'image/jpeg')),
            ],
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        UUID(body['document_id'])
        self.assertEqual(body['document_type'], 'appointment')
        self.assertEqual([page['page'] for page in body['pages']], [1, 2])
        self.assertEqual(
            [(page['width_px'], page['height_px']) for page in body['pages']],
            [(1200, 1600), (1200, 1600)],
        )
        self.assertEqual(save_upload_mock.call_count, 2)
        for call in save_upload_mock.call_args_list:
            self.assertEqual(call.args[3], 'image/jpeg')
            self.assertTrue(call.args[2].startswith(b'\xff\xd8\xff'))
        self.assertEqual(analyze_mock.await_count, 2)
        self.assertEqual(body['processing_status'], 'succeeded')
        save_document_mock.assert_called_once_with(body)

    def test_requires_api_key(self) -> None:
        response = self.client.post(
            '/api/documents',
            files=[('files', ('page.jpg', image_bytes(), 'image/jpeg'))],
        )
        self.assert_error(response, 401, 'unauthorized')

    def test_requires_at_least_one_file(self) -> None:
        response = self.client.post('/api/documents', headers=self.headers)
        self.assert_error(response, 400, 'invalid_request')

    def test_rejects_unsupported_media_type(self) -> None:
        response = self.client.post(
            '/api/documents',
            headers=self.headers,
            files=[('files', ('page.txt', b'not-an-image', 'text/plain'))],
        )
        self.assert_error(response, 415, 'unsupported_media_type')

    def test_rejects_file_over_10_mb(self) -> None:
        response = self.client.post(
            '/api/documents',
            headers=self.headers,
            files=[('files', ('page.jpg', b'x' * (10 * 1024 * 1024 + 1), 'image/jpeg'))],
        )
        self.assert_error(response, 413, 'payload_too_large')

    def test_rejects_more_than_10_files(self) -> None:
        files = [
            ('files', (f'page-{index}.jpg', image_bytes(), 'image/jpeg'))
            for index in range(11)
        ]
        response = self.client.post('/api/documents', headers=self.headers, files=files)
        self.assert_error(response, 400, 'invalid_request')

    def test_blob_not_configured(self) -> None:
        response = self.client.post(
            '/api/documents',
            headers=self.headers,
            files=[('files', ('page.jpg', image_bytes(), 'image/jpeg'))],
        )
        self.assert_error(response, 503, 'service_unavailable')

    def test_load_upload_rejects_non_uploads_ref(self) -> None:
        with self.assertRaises(ValueError):
            load_upload('results/document/result.json')


class BlobServiceTests(unittest.TestCase):
    @patch('server.services.blob._uploads_container')
    def test_save_upload_uses_private_path_and_no_overwrite(self, container_mock) -> None:
        image_ref = save_upload('document-id', 3, b'jpeg-data', 'image/jpeg')

        self.assertEqual(image_ref, 'uploads/document-id/p03.jpg')
        call = container_mock.return_value.upload_blob.call_args
        self.assertEqual(call.kwargs['name'], 'document-id/p03.jpg')
        self.assertEqual(call.kwargs['data'], b'jpeg-data')
        self.assertFalse(call.kwargs['overwrite'])
        self.assertEqual(call.kwargs['content_settings'].content_type, 'image/jpeg')
        self.assertEqual(call.kwargs['tags'], RETENTION_TAGS)
        self.assertNotIn('metadata', call.kwargs)

    @patch('server.services.blob._uploads_container')
    def test_save_document_adds_payload_retention_tag(self, container_mock) -> None:
        document_id = str(uuid4())
        save_document({'document_id': document_id, 'pages': []})

        call = container_mock.return_value.upload_blob.call_args
        self.assertEqual(call.kwargs['name'], f'{document_id}/ocr.json')
        self.assertEqual(call.kwargs['tags'], RETENTION_TAGS)

    @patch('server.services.blob._uploads_container')
    def test_load_upload_reads_bytes(self, container_mock) -> None:
        container_mock.return_value.download_blob.return_value.readall.return_value = b'image'

        with patch('server.services.operations.check_result_retention') as retention:
            self.assertEqual(load_upload('uploads/document-id/p01.jpg'), b'image')
        retention.assert_called_once_with(container_mock.return_value, 'ocr', 'document-id')
        container_mock.return_value.download_blob.assert_called_once_with('document-id/p01.jpg')


if __name__ == '__main__':
    unittest.main()
