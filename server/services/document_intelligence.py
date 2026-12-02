import logging
import os
import re
from urllib.parse import urlparse
from uuid import UUID

from azure.ai.documentintelligence.aio import DocumentIntelligenceClient
from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import AzureError, ServiceRequestError, ServiceResponseError
from azure.core.pipeline.policies import AsyncRetryPolicy


logger = logging.getLogger(__name__)
RETRYABLE_READ_STATUSES = {408, 429, 500, 502, 503, 504}


def _request_id(headers) -> str | None:
    value = headers.get('apim-request-id') or headers.get('x-ms-request-id')
    try:
        return str(UUID(value)) if isinstance(value, str) else None
    except ValueError:
        return None


class DocumentRetryPolicy(AsyncRetryPolicy):
    def is_retry(self, settings, response):
        status = response.http_response.status_code
        method = response.http_request.method.upper()
        # POST 재전송은 명시적으로 거절된 429에만 허용한다.
        retryable = status == 429 if method == 'POST' else status in RETRYABLE_READ_STATUSES
        retry = bool(settings['total'] > 0 and retryable)
        if status >= 400:
            logger.warning(
                'OCR HTTP error method=%s status=%s retry=%s request_id=%s',
                method, status, retry, _request_id(response.http_response.headers),
            )
        return retry


def error_details(error: AzureError) -> dict:
    response = getattr(error, 'response', None)
    code = getattr(getattr(error, 'error', None), 'code', None)
    if not isinstance(code, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,64}', code):
        code = None
    return {
        'error_type': type(error).__name__,
        'http_status': getattr(error, 'status_code', None),
        'azure_code': code,
        'request_id': _request_id(response.headers) if response is not None else None,
    }


def user_error(error: AzureError) -> dict:
    status = getattr(error, 'status_code', None)
    if status == 429:
        return {'code': 'ocr_throttled', 'message': '문서 인식 요청이 몰려 있습니다. 잠시 후 다시 보내 주세요.'}
    if status in {401, 403}:
        return {'code': 'ocr_access_denied', 'message': '문서 인식 서비스의 인증·접근 설정을 확인해 주세요.'}
    if isinstance(error, (ServiceRequestError, ServiceResponseError)):
        return {'code': 'ocr_connection_failed', 'message': '문서 인식 서비스에 연결하지 못했습니다.'}
    if isinstance(status, int) and status >= 500:
        return {'code': 'ocr_service_unavailable', 'message': '문서 인식 서비스가 응답하지 않습니다. 잠시 후 다시 보내 주세요.'}
    return {'code': 'ocr_failed', 'message': '문서 인식 요청에 실패했습니다.'}


class OcrNotConfigured(RuntimeError):
    pass


def layout_settings() -> tuple[str, str]:
    endpoint = os.environ.get('DI_ENDPOINT', '').strip()
    key = os.environ.get('DI_KEY', '').strip()
    address = urlparse(endpoint)
    if (
        not key or 'YOUR_' in key.upper() or 'YOUR_' in endpoint.upper()
        or address.scheme != 'https' or not address.hostname
        or address.hostname == 'portal.azure.com' or address.username or address.password
    ):
        raise OcrNotConfigured('DI_ENDPOINT and DI_KEY are required')
    return endpoint, key


async def analyze_layout(data: bytes) -> dict:
    return await _analyze(data, 'prebuilt-layout')


async def analyze_read(data: bytes) -> dict:
    return await _analyze(data, 'prebuilt-read', retries=0)


async def _analyze(data: bytes, model: str, *, retries=2) -> dict:
    endpoint, key = layout_settings()
    async with DocumentIntelligenceClient(
        endpoint, AzureKeyCredential(key), api_version='2024-11-30',
        connection_timeout=10, read_timeout=20,
        retry_policy=DocumentRetryPolicy(
            retry_total=retries, retry_connect=retries, retry_read=retries, retry_status=retries,
            retry_backoff_factor=1, retry_backoff_max=8,
        ),
    ) as client:
        poller = await client.begin_analyze_document(
            model, body=data, content_type='application/octet-stream',
        )
        return (await poller.result()).as_dict()
