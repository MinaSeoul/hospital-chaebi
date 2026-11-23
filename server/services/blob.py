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


class BlobNotConfigured(RuntimeError):
    pass


class DocumentRequestInProgress(RuntimeError):
    pass


def claim_document_request(images: list[tuple[bytes, int, int]], document_type: str | None):
    from azure.core.exceptions import ResourceNotFoundError
    from .operations import acquire
    digest = hashlib.sha256(json.dumps({
        'type': document_type, 'endpoint': os.environ.get('DI_ENDPOINT', ''),
        'policy': 'layout-prebuilt-2024-11-30-v1',
    }, sort_keys=True).encode())
    for data, width, height in images:
        digest.update(f'{len(data)}:{width}:{height}:'.encode())
        digest.update(data)
    key = digest.hexdigest()
    document_id = str(UUID(bytes=bytes.fromhex(key)[:16], version=4))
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
