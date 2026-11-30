import json
import os
import hashlib
from functools import lru_cache
from uuid import UUID

from azure.storage.blob import BlobServiceClient, ContentSettings


UPLOADS_CONTAINER = 'uploads'
RETENTION_TAG_KEY = 'retention_class'
RETENTION_TAG_VALUE = 'payload_7d'
RETENTION_TAGS = {RETENTION_TAG_KEY: RETENTION_TAG_VALUE}
# 일시적인 OCR 실패는 실패한 페이지만 다시 읽는다. 같은 사진으로 최대 3번까지 시도한다.
MAX_OCR_ATTEMPTS = 3
RETRYABLE_OCR_ERRORS = {'ocr_timeout', 'ocr_throttled', 'ocr_connection_failed', 'ocr_service_unavailable'}


class BlobNotConfigured(RuntimeError):
    pass


class DocumentRequestInProgress(RuntimeError):
    pass


def claim_document_request(images: list[tuple[bytes, int, int]], document_type: str | None,
                           device_hash: str | None = None):
    from azure.core.exceptions import ResourceNotFoundError
    from .operations import acquire
    digest = hashlib.sha256(json.dumps({
        'type': document_type, 'endpoint': os.environ.get('DI_ENDPOINT', ''),
        'policy': 'layout-prebuilt-2024-11-30-v1',
    }, sort_keys=True).encode())
    if device_hash is not None:
        digest.update(f'device:{device_hash}:'.encode('ascii'))
    for data, width, height in images:
        digest.update(f'{len(data)}:{width}:{height}:'.encode())
        digest.update(data)
    key = digest.hexdigest()
    document_id = str(UUID(bytes=bytes.fromhex(key)[:16], version=4))
    from .device_access import bind_result_owner
    bind_result_owner(_uploads_container(), 'ocr', document_id, device_hash)
    def read():
        try:
            return load_document(document_id)
        except ResourceNotFoundError:
            return None
    def publish(payload):
        if payload.get('document_id') != document_id:
            raise ValueError('Invalid staged document identity')
        save_document(payload)
        return payload
    return acquire(_uploads_container(), 'ocr', key, document_id, read, publish, f'requests/{key}.json')


def failed_pages(result: dict) -> list[dict]:
    return [{'page': page['page'], 'code': page['error']['code']}
            for page in result['pages'] if page.get('error')]


def is_retryable_failure(result: dict) -> bool:
    failures = failed_pages(result)
    return bool(failures) and all(item['code'] in RETRYABLE_OCR_ERRORS for item in failures)


def _checkpoint_name(document_id: str) -> str:
    _document_name(document_id)  # 문서 ID 형식 확인
    return f'page-checkpoints/{document_id}.json'


def save_page_checkpoint(result: dict) -> None:
    """성공한 페이지의 OCR 결과만 남겨 다음 시도에서 다시 읽지 않게 한다."""
    pages = [page for page in result['pages'] if not page.get('error') and page.get('ocr_input')]
    data = json.dumps({'document_id': result['document_id'], 'pages': pages},
                      ensure_ascii=False, allow_nan=False).encode('utf-8')
    _uploads_container().upload_blob(
        name=_checkpoint_name(result['document_id']), data=data, overwrite=True,
        content_settings=ContentSettings(content_type='application/json; charset=utf-8'),
        tags=RETENTION_TAGS)


def load_page_checkpoint(document_id: str) -> dict[int, dict]:
    from azure.core.exceptions import ResourceNotFoundError
    try:
        data = _uploads_container().download_blob(_checkpoint_name(document_id)).readall()
    except ResourceNotFoundError:
        return {}
    checkpoint = json.loads(data)
    if checkpoint.get('document_id') != document_id:
        return {}
    return {page['page']: page for page in checkpoint.get('pages', [])
            if isinstance(page, dict) and isinstance(page.get('page'), int)}


def finalize_document(claim, result: dict) -> bool:
    """결과를 확정하거나, 일시적 실패면 실패한 페이지만 다시 시도할 수 있게 열어 둔다.

    반환값: 다시 시도할 수 있게 열어 두었으면 True.
    """
    from azure.core.exceptions import AzureError
    from .operations import OperationError
    if is_retryable_failure(result) and claim.failed_attempts() + 1 < MAX_OCR_ATTEMPTS:
        try:
            save_page_checkpoint(result)
            claim.release_for_retry(failed_pages(result)[0]['code'])
        except AzureError:
            raise OperationError(503, 'result_persistence_pending', claim.operation_id, 'uncertain') from None
        return True
    publish_document(claim, result)
    return False


def publish_document(claim, result):
    from azure.core.exceptions import AzureError
    from .operations import OperationError
    staged = False
    try:
        claim.stage(result)
        staged = True
        save_document(result)
        claim.complete()
    except AzureError:
        raise OperationError(503, 'result_persistence_pending', claim.operation_id,
                             'persisting' if staged else 'uncertain', staged) from None


@lru_cache(maxsize=4)
def _service_client(connection_string: str) -> BlobServiceClient:
    return BlobServiceClient.from_connection_string(
        connection_string, connection_timeout=5, read_timeout=10, retry_total=0,
    )


def _uploads_container():
    connection_string = os.environ.get('BLOB_CONNECTION_STRING', '')
    if not connection_string:
        raise BlobNotConfigured('BLOB_CONNECTION_STRING is not configured')
    return _service_client(connection_string).get_container_client(UPLOADS_CONTAINER)


def _ensure_payload_retention_tag(container, blob_name: str) -> None:
    blob = container.get_blob_client(blob_name)
    tags = dict(blob.get_blob_tags())
    if tags.get(RETENTION_TAG_KEY) == RETENTION_TAG_VALUE:
        return
    tags[RETENTION_TAG_KEY] = RETENTION_TAG_VALUE
    blob.set_blob_tags(tags)


def save_upload(
    document_id: str,
    page: int,
    data: bytes,
    content_type: str,
) -> str:
    blob_name = f'{document_id}/p{page:02d}.jpg'
    from azure.core.exceptions import ResourceExistsError
    container = _uploads_container()
    try:
        container.upload_blob(name=blob_name, data=data, overwrite=False,
                              content_settings=ContentSettings(content_type=content_type),
                              tags=RETENTION_TAGS)
    except ResourceExistsError:
        if container.download_blob(blob_name).readall() != data:
            raise ValueError('Stored image differs from immutable input') from None
        _ensure_payload_retention_tag(container, blob_name)
    return f'{UPLOADS_CONTAINER}/{blob_name}'


def load_upload(image_ref: str) -> bytes:
    from .operations import check_result_retention
    prefix = f'{UPLOADS_CONTAINER}/'
    if not image_ref.startswith(prefix):
        raise ValueError('image_ref must start with uploads/')
    blob_name = image_ref[len(prefix):]
    parts = blob_name.split('/')
    if not blob_name or '\\' in blob_name or any(part in {'', '.', '..'} for part in parts):
        raise ValueError('invalid uploads image_ref')
    container = _uploads_container()
    check_result_retention(container, 'ocr', parts[0])
    return container.download_blob(blob_name).readall()


def _document_name(document_id: str) -> str:
    if str(UUID(document_id)) != document_id:
        raise ValueError('invalid document_id')
    return f'{document_id}/ocr.json'


def save_document(result: dict) -> None:
    name = _document_name(result['document_id'])
    data = json.dumps(result, ensure_ascii=False, allow_nan=False).encode('utf-8')
    from azure.core.exceptions import ResourceExistsError
    container = _uploads_container()
    try:
        container.upload_blob(name=name, data=data, overwrite=False,
            content_settings=ContentSettings(content_type='application/json; charset=utf-8'),
            tags=RETENTION_TAGS)
    except ResourceExistsError:
        if load_document(result['document_id']) != result:
            raise ValueError('Stored document differs from staged result') from None
        _ensure_payload_retention_tag(container, name)


def load_document(document_id: str) -> dict:
    from .operations import check_result_retention
    name = _document_name(document_id)
    container = _uploads_container()
    check_result_retention(container, 'ocr', document_id)
    data = container.download_blob(name).readall()
    return json.loads(data)
