"""Use the real Blob SDK with an in-memory HTTP transport, never Azure."""
import unittest
from azure.core import MatchConditions
from azure.core.pipeline.transport import HttpResponse, HttpTransport
from azure.storage.blob import ContainerClient


class Response(HttpResponse):
    def __init__(self, request, status, body=b'{}'):
        super().__init__(request, None)
        self.status_code = status
        self.headers = {'ETag': '"synthetic-etag"', 'Last-Modified': 'Mon, 23 Nov 2026 00:00:00 GMT',
                        'Content-Length': str(len(body)), 'Content-Range': f'bytes 0-{len(body)-1}/{len(body)}',
                        'Content-Type': 'application/json'}
        self.reason = 'synthetic'
        self._body = body
    def body(self):
        return self._body
    def stream_download(self, pipeline, **kwargs):
        class Stream:
            content_length = len(self._body)
            def __iter__(stream_self):
                return iter([self._body])
        return Stream()


class Transport(HttpTransport):
    def __init__(self):
        self.requests = []
    def open(self):
        pass
    def close(self):
        pass
    def __enter__(self):
        return self
    def __exit__(self, *_args):
        self.close()
    def send(self, request, **kwargs):
        self.requests.append(request)
        return Response(request, 206 if request.method == 'GET' else 201)


class BlobConditionalContractTests(unittest.TestCase):
    def setUp(self):
        self.transport = Transport()
        self.container = self.enterContext(ContainerClient('https://example.invalid', 'results',
            credential=None, transport=self.transport, retry_total=0))

    def test_sdk_create_and_compare_and_swap_headers(self):
        self.container.upload_blob('operation.json', b'{}', overwrite=False)
        self.assertEqual(self.transport.requests[-1].headers['If-None-Match'], '*')
        self.container.upload_blob('operation.json', b'{}', overwrite=True,
            etag='"synthetic-etag"', match_condition=MatchConditions.IfNotModified)
        self.assertEqual(self.transport.requests[-1].headers['If-Match'], '"synthetic-etag"')

    def test_downloader_exposes_etag_for_journal_reads(self):
        download = self.container.download_blob('operation.json')
        self.assertEqual(download.properties.etag, '"synthetic-etag"')
        self.assertEqual(download.readall(), b'{}')
