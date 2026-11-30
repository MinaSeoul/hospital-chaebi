"""Device ownership metadata, kept outside public payloads and AI inputs."""
import hashlib
import json
import os
import re
import secrets

from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError
from azure.storage.blob import ContentSettings
from fastapi import Header, HTTPException


TOKEN_PATTERN = re.compile(r'[A-Za-z0-9_-]{32,128}', re.ASCII)


def token_required() -> bool:
    return os.environ.get('REQUIRE_DEVICE_TOKEN', 'false').strip().lower() in {'1', 'true', 'yes', 'on'}


def current_device_hash(x_device_token: str | None = Header(default=None)) -> str | None:
    if x_device_token is None:
        if token_required():
            raise HTTPException(401, '기기 확인 정보가 필요합니다.')
        return None
    if not TOKEN_PATTERN.fullmatch(x_device_token):
        raise HTTPException(400, '기기 확인 정보 형식을 확인해 주세요.')
    return hashlib.sha256(x_device_token.encode('ascii')).hexdigest()


def _owner_name(kind: str, result_id: str) -> str:
    # IDs here have already been generated or validated by the caller.
    from uuid import UUID
    if kind not in {'ocr', 'plan'} or str(UUID(result_id)) != result_id:
        raise ValueError('Invalid result identity')
    return f'result-index/device-owners/{kind}/{result_id}.json'


def _read_owner(container, kind: str, result_id: str) -> str | None:
    try:
        record = json.loads(container.download_blob(_owner_name(kind, result_id)).readall())
    except ResourceNotFoundError:
        return None
    owner = record.get('device_token_hash')
    if not isinstance(owner, str) or not re.fullmatch(r'[0-9a-f]{64}', owner):
        raise HTTPException(404, '결과를 찾을 수 없습니다.')
    return owner


def check_result_access(container, kind: str, result_id: str, device_hash: str | None,
                        *, require_owned: bool = False) -> None:
    owner = _read_owner(container, kind, result_id)
    if owner is None:
        # Legacy access stays available during the opt-in migration only.
        if token_required() or (require_owned and device_hash is not None):
            raise HTTPException(404, '결과를 찾을 수 없습니다.')
    elif device_hash is None or not secrets.compare_digest(owner, device_hash):
        raise HTTPException(404, '결과를 찾을 수 없습니다.')


def bind_result_owner(container, kind: str, result_id: str, device_hash: str | None) -> None:
    if device_hash is None:
        check_result_access(container, kind, result_id, None)
        return
    # Create before acquiring the operation: even in-progress status is protected.
    data = json.dumps({'device_token_hash': device_hash}).encode('utf-8')
    try:
        container.upload_blob(name=_owner_name(kind, result_id), data=data, overwrite=False,
            content_settings=ContentSettings(content_type='application/json'))
    except ResourceExistsError:
        check_result_access(container, kind, result_id, device_hash)


def check_document_access(document_id: str, device_hash: str | None,
                          *, require_owned: bool = False) -> None:
    from .blob import _uploads_container
    try:
        _owner_name('ocr', document_id)
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(404, '결과를 찾을 수 없습니다.') from None
    check_result_access(_uploads_container(), 'ocr', document_id, device_hash,
                        require_owned=require_owned)


def check_plan_access(plan_id: str, device_hash: str | None) -> None:
    from .plan_repository import _PLAN_ID, _results_container
    if not _PLAN_ID.fullmatch(plan_id):
        # Existing synthetic example IDs have no ownership records.
        if token_required():
            raise HTTPException(404, '결과를 찾을 수 없습니다.')
        return
    check_result_access(_results_container(), 'plan', plan_id, device_hash)
