import json
import os
from functools import lru_cache
from uuid import UUID

from azure.storage.blob import BlobServiceClient, ContentSettings


UPLOADS_CONTAINER = 'uploads'


class BlobNotConfigured(RuntimeError):
    pass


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


def save_upload(
    document_id: str,
    page: int,
    data: bytes,
    content_type: str,
) -> str:
    blob_name = f'{document_id}/p{page:02d}.jpg'
    _uploads_container().upload_blob(
        name=blob_name,
        data=data,
        overwrite=False,
        content_settings=ContentSettings(content_type=content_type),
    )
    return f'{UPLOADS_CONTAINER}/{blob_name}'


def load_upload(image_ref: str) -> bytes:
    prefix = f'{UPLOADS_CONTAINER}/'
    if not image_ref.startswith(prefix):
        raise ValueError('image_ref must start with uploads/')
    blob_name = image_ref[len(prefix):]
    parts = blob_name.split('/')
    if not blob_name or '\\' in blob_name or any(part in {'', '.', '..'} for part in parts):
        raise ValueError('invalid uploads image_ref')
    return _uploads_container().download_blob(blob_name).readall()


def _document_name(document_id: str) -> str:
    if str(UUID(document_id)) != document_id:
        raise ValueError('invalid document_id')
    return f'{document_id}/ocr.json'


def save_document(result: dict) -> None:
    name = _document_name(result['document_id'])
    data = json.dumps(result, ensure_ascii=False, allow_nan=False).encode('utf-8')
    _uploads_container().upload_blob(
        name=name, data=data, overwrite=False,
        content_settings=ContentSettings(content_type='application/json; charset=utf-8'),
    )


def load_document(document_id: str) -> dict:
    name = _document_name(document_id)
    data = _uploads_container().download_blob(name).readall()
    return json.loads(data)
