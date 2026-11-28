import asyncio
import json
import os
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from azure.ai.documentintelligence.aio import DocumentIntelligenceClient as SdkClient
from azure.core.exceptions import HttpResponseError, ServiceRequestError, ServiceResponseError
from azure.core.pipeline.transport import AsyncHttpResponse, AsyncHttpTransport
from requests.structures import CaseInsensitiveDict

from server.services.document_intelligence import (
    OcrNotConfigured, analyze_layout, analyze_read, error_details, layout_settings, user_error,
)


class TestResponse(AsyncHttpResponse):
    def __init__(self, request, status, body, headers):
        super().__init__(request, None)
        self.status_code = status
        self.headers = CaseInsensitiveDict({'Content-Type': 'application/json', **headers})
        self.content_type = 'application/json'
        self.reason = str(status)
        self._body = json.dumps(body).encode()

    def body(self):
        return self._body

    async def read(self):
        return self._body

    async def close(self):
        pass

    async def iter_bytes(self):
        yield self._body

    def json(self):
        return json.loads(self._body)


class SequenceTransport(AsyncHttpTransport):
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []
        self.delays = []
        self.closed = False

    async def open(self):
        pass

    async def close(self):
        self.closed = True

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.close()

    async def send(self, request, **kwargs):
        self.requests.append((request.method, request.url))
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return TestResponse(request, *response)

    async def sleep(self, duration):
        self.delays.append(duration)


class LayoutClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_sdk_receives_image_bytes_once_and_closes_client(self):
        with patch.dict(os.environ, {
            'DI_ENDPOINT': 'https://example.cognitiveservices.azure.com/', 'DI_KEY': 'test-only',
        }), patch('server.services.document_intelligence.DocumentIntelligenceClient') as constructor:
            client = constructor.return_value.__aenter__.return_value
            result = MagicMock()
            result.as_dict.return_value = {'modelId': 'prebuilt-layout'}
            poller = MagicMock()
            poller.result = AsyncMock(return_value=result)
            client.begin_analyze_document = AsyncMock(return_value=poller)
            self.assertEqual(await analyze_layout(b'image'), result.as_dict.return_value)
            client.begin_analyze_document.assert_awaited_once_with(
                'prebuilt-layout', body=b'image', content_type='application/octet-stream',
            )
            constructor.return_value.__aexit__.assert_awaited_once()

    async def test_cancellation_closes_client(self):
        async def wait():
            await asyncio.sleep(30)

        with patch.dict(os.environ, {
            'DI_ENDPOINT': 'https://example.cognitiveservices.azure.com/', 'DI_KEY': 'test-only',
        }), patch('server.services.document_intelligence.DocumentIntelligenceClient') as constructor:
            client = constructor.return_value.__aenter__.return_value
            poller = MagicMock()
            poller.result = AsyncMock(side_effect=wait)
            client.begin_analyze_document = AsyncMock(return_value=poller)
            with self.assertRaises(TimeoutError):
                async with asyncio.timeout(0.01):
                    await analyze_layout(b'image')
            constructor.return_value.__aexit__.assert_awaited_once()

    def test_invalid_settings(self):
        for endpoint, key in [('', ''), ('http://example.com', 'key'),
                              ('https://portal.azure.com', 'key'),
                              ('https://YOUR_RESOURCE_NAME.cognitiveservices.azure.com/', 'key')]:
            with self.subTest(endpoint=endpoint), patch.dict(os.environ, {'DI_ENDPOINT': endpoint, 'DI_KEY': key}):
                with self.assertRaises(OcrNotConfigured):
                    layout_settings()


class LayoutRetryTests(unittest.IsolatedAsyncioTestCase):
    accepted = (202, {}, {
        'Operation-Location': 'https://example.cognitiveservices.azure.com/documentintelligence/results/test',
    })
    completed = (200, {
        'status': 'succeeded', 'createdDateTime': '2026-11-22T00:00:00Z',
        'lastUpdatedDateTime': '2026-11-22T00:00:01Z',
        'analyzeResult': {'apiVersion': '2024-11-30', 'modelId': 'prebuilt-layout', 'content': 'sample'},
    }, {})

    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            'DI_ENDPOINT': 'https://example.cognitiveservices.azure.com/', 'DI_KEY': 'test-only-key',
        }))

    async def run_sequence(self, responses, analyze=analyze_layout):
        self.transport = SequenceTransport(responses)

        def client(endpoint, credential, **kwargs):
            return SdkClient(endpoint, credential, transport=self.transport, polling_interval=0, **kwargs)

        with patch('server.services.document_intelligence.DocumentIntelligenceClient', side_effect=client):
            return await analyze(b'private-document')

    async def test_optional_read_does_not_retry_throttled_post_or_poll(self):
        failure = (429, {'error': {'code': 'RateLimitExceeded'}}, {'Retry-After': '60'})
        for responses, methods in [([failure], ['POST']), ([self.accepted,failure], ['POST','GET'])]:
            with self.assertRaises(HttpResponseError):
                await self.run_sequence(responses, analyze_read)
            self.assertEqual([method for method, _ in self.transport.requests], methods)
            self.assertTrue(self.transport.closed)

    async def test_post_throttle_respects_retry_after(self):
        result = await self.run_sequence([
            (429, {'error': {'code': 'RateLimitExceeded'}}, {'Retry-After': '2'}),
            self.accepted, self.completed,
        ])
        self.assertEqual(result['content'], 'sample')
        self.assertEqual([method for method, _ in self.transport.requests], ['POST', 'POST', 'GET'])
        self.assertIn(2, self.transport.delays)
        self.assertTrue(self.transport.closed)

    async def test_poll_retry_does_not_resubmit_document(self):
        result = await self.run_sequence([
            self.accepted, (429, {'error': {'code': 'RateLimitExceeded'}}, {'Retry-After': '1'}),
            (503, {'error': {'code': 'ServiceUnavailable'}}, {}), self.completed,
        ])
        self.assertEqual(result['content'], 'sample')
        self.assertEqual([method for method, _ in self.transport.requests], ['POST', 'GET', 'GET', 'GET'])
        self.assertEqual(len({url for method, url in self.transport.requests if method == 'GET'}), 1)

    async def test_retry_budget_is_bounded(self):
        failure = (429, {'error': {'code': 'RateLimitExceeded'}}, {'Retry-After': '1'})
        with self.assertRaises(HttpResponseError):
            await self.run_sequence([failure, failure, failure])
        self.assertEqual(len(self.transport.requests), 3)
        self.assertTrue(self.transport.closed)

    async def test_auth_and_invalid_input_are_not_retried(self):
        for status in (400, 401, 403):
            with self.subTest(status=status), self.assertRaises(HttpResponseError):
                await self.run_sequence([(status, {'error': {'code': 'Denied'}}, {'Retry-After': '1'})])
            self.assertEqual(len(self.transport.requests), 1)

    async def test_ambiguous_post_failure_is_not_replayed(self):
        for failure in ((503, {'error': {'code': 'ServiceUnavailable'}}, {}),
                        ServiceResponseError('private-url'), ServiceRequestError('private-url')):
            with self.subTest(failure=type(failure).__name__), self.assertRaises(
                (HttpResponseError, ServiceRequestError, ServiceResponseError),
            ):
                await self.run_sequence([failure])
            self.assertEqual(len(self.transport.requests), 1)

    async def test_poll_transport_failure_is_retried(self):
        result = await self.run_sequence([self.accepted, ServiceResponseError('private-url'), self.completed])
        self.assertEqual(result['content'], 'sample')
        self.assertEqual([method for method, _ in self.transport.requests], ['POST', 'GET', 'GET'])

    async def test_retry_wait_is_cancelled_by_document_timeout(self):
        async def wait(_seconds):
            await asyncio.Event().wait()

        with patch.object(SequenceTransport, 'sleep', side_effect=wait):
            with self.assertRaises(TimeoutError):
                async with asyncio.timeout(0.02):
                    await self.run_sequence([(429, {'error': {'code': 'RateLimitExceeded'}}, {'Retry-After': '60'})])
        self.assertEqual(len(self.transport.requests), 1)
        self.assertTrue(self.transport.closed)

    async def test_error_details_preserve_status_and_request_id_without_error_body(self):
        request_id = '01234567-89ab-cdef-0123-456789abcdef'
        try:
            await self.run_sequence([(403, {'error': {'code': 'Forbidden', 'message': 'private-document'}}, {
                'apim-request-id': request_id,
            })])
        except HttpResponseError as error:
            details = error_details(error)
            self.assertEqual(details['http_status'], 403)
            self.assertEqual(details['azure_code'], 'Forbidden')
            self.assertEqual(details['request_id'], request_id)
            self.assertNotIn('private-document', json.dumps(details))
            self.assertEqual(user_error(error)['code'], 'ocr_access_denied')
        else:
            self.fail('Expected an Azure error')


if __name__ == '__main__':
    unittest.main()
