"""Real PNG/OCR conversion/Vision builder/Blob repositories; network boundaries only."""
import copy
import json
import os
from io import BytesIO
from pathlib import Path
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import AsyncMock, MagicMock, patch

from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError, ServiceRequestError
from fastapi.testclient import TestClient
import httpx2
from openai import APIConnectionError, APITimeoutError, BadRequestError, InternalServerError, RateLimitError
from openai.types.chat import ChatCompletion
from PIL import Image

from server.main import create_app
from server.services.blob import load_document
from server.services.plan_inputs import load_document_input, DocumentNotReady, InputsUnavailable
from server.services.plan_repository import claim_plan_request, PlanRequestInProgress
from server.services.operations import OperationError
from server.services.vision import DocumentInput, PageInput, VisionFailed, interpret_document

ROOT = Path(__file__).resolve().parents[2]


from server.tests.storage_fakes import MemoryContainer


class OfflineIntegrationTests(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            'API_KEY': 'synthetic-app-test', 'DI_KEY': 'synthetic-di-test',
            'DI_ENDPOINT': 'https://example.invalid/',
            'AZURE_OPENAI_ENDPOINT': 'https://example.invalid/',
            'AZURE_OPENAI_KEY': 'synthetic-vision-test',
            'AZURE_OPENAI_DEPLOYMENT': 'synthetic-offline',
        }))
        self.uploads, self.results = MemoryContainer(), MemoryContainer()
        self.enterContext(patch('server.services.blob._uploads_container', return_value=self.uploads))
        self.enterContext(patch('server.services.plan_repository._results_container', return_value=self.results))
        self.raw = json.loads((ROOT/'eval/fixtures/appointment_sample.layout.json').read_text(encoding='utf-8'))
        self.ocr = self.enterContext(patch('server.services.document_analysis.analyze_layout', new_callable=AsyncMock, return_value=self.raw))
        response = json.loads((ROOT/'server/tests/fixtures/vision_chat_completion.synthetic.json').read_text(encoding='utf-8'))['response']
        # Keep the real SDK client, real interpret_document, and real messages.
        self.completion = self.enterContext(patch('openai.resources.chat.completions.Completions.create',
            return_value=ChatCompletion.model_validate(response)))
        self.client = self.enterContext(TestClient(create_app(), raise_server_exceptions=False))
        self.headers = {'X-API-Key': 'synthetic-app-test'}

    def upload(self):
        response = self.client.post('/api/documents', headers=self.headers, files=[
            ('files', ('synthetic.png', (ROOT/'eval/fixtures/appointment_sample.png').read_bytes(), 'image/png'))])
        self.assertEqual(response.status_code, 200)
        return response.json()

    def plan(self, document_id):
        return self.client.post('/api/plans', headers=self.headers, json={'document_ids': [document_id]})

    def update_document(self, document):
        self.uploads.files[f"{document['document_id']}/ocr.json"] = json.dumps(document).encode()

    def test_png_to_saved_plan_and_idempotent_get(self):
        document = self.upload()
        self.assertEqual(load_document(document['document_id']), document)
        normalized = self.ocr.call_args.args[0]
        with Image.open(BytesIO(normalized)) as image:
            self.assertEqual(image.format, 'JPEG')
            self.assertEqual(image.size, (1200, 1600))
        response = self.plan(document['document_id'])
        self.assertEqual(response.status_code, 200)
        plan = response.json()
        self.assertNotEqual(plan['document_id'], document['document_id'])
        self.assertEqual(plan['document']['pages'][0]['masked_image_id'], document['pages'][0]['file_id'])
        self.assertEqual(plan['events'][0]['fields']['date']['value'], '2026-11-25')
        self.assertIn('candidates', plan['events'][0]['fields']['date'])
        self.assertEqual([t['kind'] for t in plan['events'][0]['times']], ['appointment', 'arrive_by'])
        content = self.completion.call_args.kwargs['messages'][1]['content']
        self.assertIn('E3', content[0]['text'])
        self.assertTrue(content[-1]['image_url']['url'].startswith('data:image/jpeg;base64,'))
        read = self.client.get('/api/plans/'+plan['document_id'], headers=self.headers)
        self.assertEqual(read.json(), plan)
        again = self.plan(document['document_id'])
        self.assertEqual(again.json(), plan)
        self.assertEqual(self.completion.call_count, 1)
        self.assertEqual(self.ocr.await_count, 1)
        replay_upload = self.upload()
        self.assertEqual(replay_upload, document)
        self.assertEqual(self.ocr.await_count, 1)

    def test_pending_upload_claim_does_not_start_ocr(self):
        from server.services.blob import claim_document_request
        from server.routers.documents import _jpeg_and_size
        normalized = _jpeg_and_size((ROOT/'eval/fixtures/appointment_sample.png').read_bytes())
        claim_document_request([normalized], None)
        response = self.client.post('/api/documents', headers=self.headers, files=[
            ('files', ('synthetic.png', (ROOT/'eval/fixtures/appointment_sample.png').read_bytes(), 'image/png'))])
        self.assertEqual(response.status_code, 409)
        self.ocr.assert_not_called()

    def test_pending_claim_prevents_another_paid_call(self):
        document = self.upload()
        claim_plan_request([document['document_id']])
        self.assertEqual(self.plan(document['document_id']).status_code, 409)
        self.completion.assert_not_called()

    def test_concurrent_claims_have_one_winner(self):
        document = self.upload()
        def claim():
            try:
                claim_plan_request([document['document_id']])
                return 'claimed'
            except OperationError:
                return 'pending'
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: claim(), range(2)))
        self.assertCountEqual(outcomes, ['claimed', 'pending'])
        self.completion.assert_not_called()

    def test_failed_ocr_upload_replay_is_bounded(self):
        # 일시적 실패는 같은 사진으로 최대 3번까지만 다시 읽고, 그 뒤에는 OCR을 다시 부르지 않는다.
        self.ocr.side_effect = ServiceRequestError('synthetic provider failure')
        def post():
            return self.client.post('/api/documents', headers=self.headers, files=[
                ('files', ('synthetic.png', (ROOT/'eval/fixtures/appointment_sample.png').read_bytes(), 'image/png'))])
        self.assertEqual([post().status_code for _ in range(5)], [502] * 5)
        self.assertEqual(self.ocr.await_count, 3)

    def test_retried_ocr_upload_can_be_planned(self):
        self.ocr.side_effect = [ServiceRequestError('synthetic provider failure'), self.raw]
        failed = self.client.post('/api/documents', headers=self.headers, files=[
            ('files', ('synthetic.png', (ROOT/'eval/fixtures/appointment_sample.png').read_bytes(), 'image/png'))])
        self.assertEqual(failed.status_code, 502)
        document = self.upload()
        self.assertEqual(document['document_id'], failed.json()['detail']['document_id'])
        self.assertEqual(self.plan(document['document_id']).status_code, 200)

    def test_malformed_image_identity_is_not_sent_to_vision(self):
        document = self.upload()
        document['pages'][0]['ocr_input']['image'] = ['invalid']
        self.update_document(document)
        self.assertEqual(self.plan(document['document_id']).status_code, 409)
        self.completion.assert_not_called()

    def test_openapi_contains_document_binary_upload_and_plan_creation(self):
        schema = self.client.get('/openapi.json').json()
        self.assertIn('post', schema['paths']['/api/plans'])
        self.assertIn('get', schema['paths']['/api/documents/{document_id}'])
        body = schema['paths']['/api/documents']['post']['requestBody']['content']['multipart/form-data']['schema']
        value = schema['components']['schemas'][body['$ref'].split('/')[-1]]['properties']['files']
        self.assertEqual(value['items']['format'], 'binary')

    def connection_error(self):
        return APIConnectionError(request=httpx2.Request('POST', 'https://example.invalid/'))

    def test_content_failure_is_not_retried(self):
        # 잘린 응답처럼 다시 불러도 같을 실패는 한 번에 끝낸다.
        document = self.upload()
        self.completion.return_value.choices[0].finish_reason = 'length'
        first = self.plan(document['document_id'])
        self.assertEqual(first.status_code, 502)
        self.assertEqual(first.json()['detail']['state'], 'uncertain')
        self.assertEqual(first.json()['detail']['failed_documents'][0]['code'], 'vision_unreadable')
        self.assertIn('다시 찍어', first.json()['message'])
        self.assertEqual(self.plan(document['document_id']).status_code, 422)
        self.assertEqual(self.completion.call_count, 1)

    def test_transient_vision_failure_is_retried_at_most_three_times(self):
        document = self.upload()
        self.completion.side_effect = self.connection_error()
        responses = [self.plan(document['document_id']) for _ in range(4)]
        self.assertEqual([r.status_code for r in responses], [502, 502, 502, 422])
        self.assertEqual([r.json()['detail']['state'] for r in responses[:3]], ['retryable', 'retryable', 'uncertain'])
        self.assertEqual(responses[0].json()['detail']['failed_documents'],
                         [{'position': 1, 'document_id': document['document_id'], 'code': 'vision_unavailable'}])
        self.assertEqual(self.completion.call_count, 3)

    def test_invalid_json_is_not_retried(self):
        # 형식이 깨진 응답도 다시 불러도 같을 실패라 한 번에 끝낸다.
        document = self.upload()
        self.completion.return_value.choices[0].message.content = '{not json'
        first = self.plan(document['document_id'])
        self.assertEqual(first.status_code, 502)
        self.assertEqual((first.json()['detail']['state'], first.json()['detail']['retryable']), ('uncertain', False))
        self.assertEqual(first.json()['detail']['failed_documents'][0]['code'], 'vision_unreadable')
        self.assertEqual(self.plan(document['document_id']).status_code, 422)
        self.assertEqual(self.completion.call_count, 1)

    def test_vision_timeout_is_retried_at_most_three_times(self):
        document = self.upload()
        self.completion.side_effect = APITimeoutError(request=httpx2.Request('POST', 'https://example.invalid/'))
        responses = [self.plan(document['document_id']) for _ in range(4)]
        self.assertEqual([r.status_code for r in responses], [504, 504, 504, 422])
        self.assertEqual([r.json()['detail']['state'] for r in responses[:3]], ['retryable', 'retryable', 'uncertain'])
        self.assertEqual(responses[0].json()['detail']['failed_documents'][0]['code'], 'vision_timeout')
        self.assertEqual(self.completion.call_count, 3)

    def test_vision_status_errors_are_classified_by_retryability(self):
        # 429·5xx는 일시적 실패(다시 부를 수 있음), 그 밖의 4xx는 다시 불러도 같은 실패.
        request = httpx2.Request('POST', 'https://example.invalid/')
        cases = [(RateLimitError, 429, True), (InternalServerError, 500, True), (BadRequestError, 400, False)]
        document = DocumentInput(document_id='synthetic-doc', pages=[
            PageInput(file_id='synthetic-file', page=1, image=b'\xff\xd8synthetic', ocr_input=None)])
        for error_type, status, retryable in cases:
            with self.subTest(status=status):
                client = MagicMock()
                client.chat.completions.create.side_effect = error_type(
                    'synthetic', response=httpx2.Response(status, request=request), body=None)
                with self.assertRaises(VisionFailed) as raised:
                    interpret_document(document, client)
                self.assertEqual(raised.exception.retryable, retryable)
                self.assertEqual(client.chat.completions.create.call_count, 1)

    def test_document_without_text_or_image_is_not_sent_to_vision(self):
        # OCR 글자도 이미지도 없으면 결과가 뻔하므로 호출 자체를 하지 않는다(비용 0).
        client = MagicMock()
        empty = DocumentInput(document_id='synthetic-doc', pages=[
            PageInput(file_id='synthetic-file', page=1, image=None, ocr_input=None)])
        with self.assertRaises(VisionFailed) as raised:
            interpret_document(empty, client)
        self.assertFalse(raised.exception.retryable)
        client.chat.completions.create.assert_not_called()

    def wait_for_state(self, operation_id, state):
        for _ in range(100):
            status = self.client.get(f'/api/operations/{operation_id}', headers=self.headers).json()
            if status['state'] == state:
                return status
            time.sleep(0.02)
        self.fail(f'operation never reached {state}: {status}')

    def test_retry_while_interpretation_is_still_running_does_not_call_again(self):
        # 시간 안에 끝나지 않은 호출이 돌고 있는 동안 다시 보내도 Vision을 또 부르지 않는다.
        document = self.upload()
        release = threading.Event()
        answer = self.completion.return_value
        def slow(*_args, **_kwargs):
            release.wait(5)
            return answer
        self.completion.side_effect = slow
        with patch('server.routers.plans.REQUEST_BUDGET_SECONDS', 0.2):
            first = self.plan(document['document_id'])
            self.assertEqual(first.status_code, 504)
            detail = first.json()['detail']
            self.assertEqual((detail['state'], detail['retryable']), ('calling', False))
            self.assertEqual(detail['failed_documents'][0]['code'], 'vision_running')
            again = self.plan(document['document_id'])
            self.assertEqual(again.status_code, 409)
            self.assertEqual(again.json()['error_code'], 'analysis_in_progress')
            self.assertEqual(self.completion.call_count, 1)
            release.set()  # 뒤에서 돌던 호출이 끝나 해석을 저장하고 다시 시도를 연다
            self.wait_for_state(detail['operation_id'], 'retryable')
        self.assertEqual(self.plan(document['document_id']).status_code, 200)
        self.assertEqual(self.completion.call_count, 1)  # 저장된 해석을 씀

    def test_retry_while_finished_interpretation_is_still_being_saved_does_not_call_again(self):
        # 분석은 끝났지만 저장이 늦어지는 동안 다시 보내도 같은 문서를 다시 분석하지 않는다.
        document = self.upload()
        saving, release = threading.Event(), threading.Event()
        from server.services.vision_cache import save_cached_result as real_save
        def slow_save(*args):
            saving.set()
            release.wait(5)
            return real_save(*args)
        results = {}
        with patch('server.routers.plans.save_cached_result', side_effect=slow_save):
            worker = threading.Thread(target=lambda: results.setdefault('first', self.plan(document['document_id'])))
            worker.start()
            self.assertTrue(saving.wait(5))
            again = self.plan(document['document_id'])
            self.assertEqual(again.status_code, 409)
            self.assertEqual(again.json()['error_code'], 'analysis_in_progress')
            release.set()
            worker.join(5)
        self.assertEqual(results['first'].status_code, 200)
        self.assertEqual(self.completion.call_count, 1)

    def test_running_call_whose_save_is_slow_is_reopened_only_after_saving(self):
        # 시간 안에 끝나지 않은 호출이 끝난 뒤 저장이 늦어져도, 저장이 끝나기 전에는 다시 열지 않는다.
        document = self.upload()
        call_release, save_release, saving = threading.Event(), threading.Event(), threading.Event()
        answer = self.completion.return_value
        self.completion.side_effect = lambda *a, **k: (call_release.wait(5), answer)[1]
        from server.services.vision_cache import save_cached_result as real_save
        def slow_save(*args):
            saving.set()
            save_release.wait(5)
            return real_save(*args)
        with patch('server.routers.plans.REQUEST_BUDGET_SECONDS', 0.2), \
                patch('server.routers.plans.save_cached_result', side_effect=slow_save):
            first = self.plan(document['document_id'])
            self.assertEqual(first.json()['detail']['state'], 'calling')
            call_release.set()  # 분석은 끝났지만 저장이 늦어지는 중
            self.assertTrue(saving.wait(5))
            self.assertEqual(self.plan(document['document_id']).status_code, 409)
            self.assertEqual(self.completion.call_count, 1)
            save_release.set()
            self.wait_for_state(first.json()['detail']['operation_id'], 'retryable')
        self.assertEqual(self.plan(document['document_id']).status_code, 200)
        self.assertEqual(self.completion.call_count, 1)

    def test_unsaved_interpretation_is_not_reopened_for_another_paid_call(self):
        # 해석은 성공했는데 저장을 못 했으면, 다시 열어 같은 문서에 또 비용을 쓰지 않는다.
        first, second = self.upload(), self.second_document()
        calls, lock = [], threading.Lock()
        good = self.completion.return_value
        def answer(*_args, **_kwargs):
            with lock:
                calls.append(1)
                if len(calls) == 2:
                    raise self.connection_error()
                return good
        self.completion.side_effect = answer
        ids = [first['document_id'], second['document_id']]
        with patch('server.services.plan_builder.validate_hospital_merge'), \
                patch('server.routers.plans.save_cached_result', return_value=False):
            response = self.client.post('/api/plans', headers=self.headers, json={'document_ids': ids})
        self.assertEqual(response.status_code, 502)
        self.assertEqual((response.json()['detail']['state'], response.json()['detail']['retryable']), ('uncertain', False))
        self.assertEqual(len(calls), 2)

    def second_document(self):
        # 같은 크기에 픽셀 하나만 다른 사진 → 다른 문서 ID
        image = Image.open(ROOT/'eval/fixtures/appointment_sample.png').convert('RGB')
        image.putpixel((0, 0), (1, 2, 3))
        output = BytesIO()
        image.save(output, format='PNG')
        response = self.client.post('/api/documents', headers=self.headers,
                                    files=[('files', ('other.png', output.getvalue(), 'image/png'))])
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_retry_reinterprets_only_the_failed_document(self):
        first, second = self.upload(), self.second_document()
        self.assertNotEqual(first['document_id'], second['document_id'])
        good = self.completion.return_value
        calls, lock = [], threading.Lock()
        def answer(*_args, **_kwargs):
            with lock:
                calls.append(1)
                if len(calls) == 2:  # 첫 시도에서 두 문서 중 하나만 일시적으로 실패
                    raise self.connection_error()
                return good
        self.completion.side_effect = answer
        ids = [first['document_id'], second['document_id']]
        with patch('server.services.plan_builder.validate_hospital_merge'):
            failed = self.client.post('/api/plans', headers=self.headers, json={'document_ids': ids})
            self.assertEqual(failed.status_code, 502)
            detail = failed.json()['detail']
            self.assertEqual(detail['state'], 'retryable')
            self.assertEqual(len(detail['failed_documents']), 1)
            self.assertIn('나머지만', failed.json()['message'])
            retried = self.client.post('/api/plans', headers=self.headers, json={'document_ids': ids})
        self.assertEqual(retried.status_code, 200)
        self.assertEqual(len(calls), 3)  # 첫 시도 2번 + 다시 시도는 실패한 문서 1번만

    def test_saved_interpretation_is_reused_for_a_new_document_set(self):
        first, second = self.upload(), self.second_document()
        self.assertEqual(self.plan(first['document_id']).status_code, 200)
        self.assertEqual(self.completion.call_count, 1)
        with patch('server.services.plan_builder.validate_hospital_merge'):
            response = self.client.post('/api/plans', headers=self.headers,
                                        json={'document_ids': [first['document_id'], second['document_id']]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.completion.call_count, 2)  # 첫 문서는 저장된 해석을 다시 씀

    def test_missing_image_prevents_vision(self):
        document = self.upload()
        del self.uploads.files[document['pages'][0]['image_ref'].removeprefix('uploads/')]
        self.assertEqual(self.plan(document['document_id']).status_code, 409)
        self.completion.assert_not_called()

    def test_failed_ocr_prevents_vision(self):
        document = self.upload()
        document['processing_status'] = 'failed'
        self.update_document(document)
        response = self.plan(document['document_id'])
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()['error_code'], 'document_ocr_failed')
        self.completion.assert_not_called()

    def test_partial_ocr_keeps_candidates_and_requires_review(self):
        document = self.upload()
        document['processing_status'] = 'partial'
        document['pages'][0]['processing_status'] = 'partial'
        self.update_document(document)
        response = self.plan(document['document_id'])
        self.assertEqual(response.status_code, 200)
        value = response.json()['events'][0]['fields']['date']
        self.assertTrue(value['needs_review'])
        self.assertIn('candidates', value)

    def test_partial_document_is_planned_from_pages_that_were_read(self):
        # 여러 장 중 끝내 읽지 못한 장이 있으면 그 장만 빼고 일정을 만든다.
        png = (ROOT/'eval/fixtures/appointment_sample.png').read_bytes()
        response = self.client.post('/api/documents', headers=self.headers, files=[
            ('files', ('p1.png', png, 'image/png')), ('files', ('p2.png', png, 'image/png'))])
        self.assertEqual(response.status_code, 200)
        document = response.json()
        document['processing_status'] = 'partial'
        document['pages'][0].update(processing_status='failed', ocr_input=None, error={'code': 'ocr_failed'})
        self.update_document(document)
        response = self.plan(document['document_id'])
        self.assertEqual(response.status_code, 200)
        plan = response.json()
        self.assertEqual(plan['document']['completeness'], 'missing_pages')
        self.assertEqual(plan['document']['pages'],
                         [{'number': 1, 'masked_image_id': document['pages'][1]['file_id']}])
        self.assertTrue(all(item['page'] == 1 for item in plan['evidence']))
        self.assertEqual(self.completion.call_count, 1)

    def test_complete_document_keeps_unknown_completeness(self):
        document = self.upload()
        self.assertEqual(self.plan(document['document_id']).json()['document']['completeness'], 'unknown')

    def test_partial_with_failed_page_prevents_vision(self):
        document = self.upload()
        document['processing_status'] = 'partial'
        document['pages'][0].update(processing_status='failed', ocr_input=None, error={'code': 'ocr_failed'})
        self.update_document(document)
        response = self.plan(document['document_id'])
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()['error_code'], 'document_ocr_failed')
        self.completion.assert_not_called()

    def test_blob_read_failure_is_503_and_sanitized(self):
        document = self.upload()
        with patch('server.services.blob.load_upload', side_effect=ServiceRequestError('private sentinel')):
            response = self.plan(document['document_id'])
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('private sentinel', response.text)
        self.completion.assert_not_called()

    def test_save_failure_blocks_success_and_paid_retry(self):
        document = self.upload()
        with patch('server.routers.plans.save_plan', side_effect=ServiceRequestError('private sentinel')):
            response = self.plan(document['document_id'])
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.plan(document['document_id']).status_code, 200)
        self.assertEqual(self.completion.call_count, 1)
