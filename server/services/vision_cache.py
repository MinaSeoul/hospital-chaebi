"""문서별 Vision 해석 결과를 저장해, 다시 시도할 때 이미 해석한 문서는 다시 호출하지 않게 한다.

- 저장하는 것은 모델 출력(output)뿐이다. 근거 목록은 같은 문서 입력에서 다시 만든다.
- 캐시 키: 문서·배포·프롬프트·스키마·근거 목록·이미지 해시.
- 저장소 문제는 해석 실패로 만들지 않는다. 저장된 결과가 없을 때처럼 Vision을 부른다.
"""
import hashlib
import json
import logging
import os
from datetime import datetime, timedelta

from azure.storage.blob import ContentSettings

from .operations import RESULT_RETENTION_SECONDS, now, stamp
from .vision import (
    OUTPUT_SCHEMA, SYSTEM_PROMPT, DocumentInput, VisionResult, collect_evidence, deployment_name,
    render_evidence,
)
from .visual_reading import PROMPT as READING_PROMPT, VERSION as READING_VERSION, confirmed


logger = logging.getLogger(__name__)
PREFIX = 'vision-results'


def _container():
    from .plan_repository import _results_container
    return _results_container()


def _key(document: DocumentInput) -> str:
    identity = json.dumps({
        'document_id': document.document_id,
        'pages': [{'file_id': page.file_id, 'page': page.page,
                   'image_sha256': hashlib.sha256(page.image).hexdigest() if page.image else None}
                  for page in document.pages],
        'evidence': render_evidence(collect_evidence(document)),
        'deployment': deployment_name(),
        'endpoint': os.environ.get('AZURE_OPENAI_ENDPOINT', '').rstrip('/'),
        'detail': os.environ.get('VISION_IMAGE_DETAIL', 'auto'),
        'prompt': SYSTEM_PROMPT,
        'schema': OUTPUT_SCHEMA,
        'reading_check': {'version': READING_VERSION, 'prompt': READING_PROMPT},
    }, sort_keys=True, ensure_ascii=False).encode('utf-8')
    return hashlib.sha256(identity).hexdigest()


def load_cached_result(document: DocumentInput) -> VisionResult | None:
    from azure.core.exceptions import ResourceNotFoundError
    try:
        data = _container().download_blob(f'{PREFIX}/{_key(document)}.json').readall()
        record = json.loads(data)
        if record.get('document_id') != document.document_id:
            return None
        if datetime.fromisoformat(record['expires_at']) <= now():
            return None
        evidence = collect_evidence(document)
        confirmations = record.get('reading_confirmations') or {}
        for key, item in evidence.items():
            proof = confirmations.get(key) if isinstance(confirmations, dict) else None
            if isinstance(proof, dict):
                item.reading_confirmation = proof
                if not confirmed(item):
                    item.reading_confirmation = None
        return VisionResult(document_id=document.document_id, output=record['output'], evidence=evidence,
                            image_pages=[page.page for page in document.pages if page.image],
                            reading_check=record.get('reading_check') or {})
    except ResourceNotFoundError:
        return None
    except Exception as exc:  # 저장소·형식 문제는 '저장된 결과 없음'으로 본다
        logger.warning('Vision cache read skipped error=%s', type(exc).__name__)
        return None


def save_cached_result(document: DocumentInput, result: VisionResult) -> bool:
    """저장했거나 이미 저장돼 있으면 True."""
    from azure.core.exceptions import ResourceExistsError
    try:
        data = json.dumps({
            'document_id': document.document_id,
            'output': result.output,
            'reading_confirmations': {key: item.reading_confirmation for key, item in result.evidence.items()
                                      if confirmed(item)},
            'reading_check': result.reading_check,
            'expires_at': stamp(now() + timedelta(seconds=RESULT_RETENTION_SECONDS)),
        }, ensure_ascii=False, allow_nan=False).encode('utf-8')
        _container().upload_blob(
            name=f'{PREFIX}/{_key(document)}.json', data=data, overwrite=False,
            content_settings=ContentSettings(content_type='application/json; charset=utf-8'))
        return True
    except ResourceExistsError:
        return True
    except Exception as exc:
        logger.warning('Vision cache write failed error=%s', type(exc).__name__)
        return False
