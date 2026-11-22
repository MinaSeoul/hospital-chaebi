"""POST /api/plans의 입력: document_id로 OCR 결과(DocumentEvidence)와 가린 이미지를 읽는다.

OCR 결과 저장(save_document)과 읽기(load_document, load_upload)는 정백팀의 services/blob.py가 맡는다
(feature/ocr 브랜치). 그 모듈이 아직 main에 없을 수 있어서 호출할 때 불러온다.
"""
import re

from .vision import DocumentInput, PageInput


_DOCUMENT_ID = re.compile(r'^[A-Za-z0-9_-]{1,64}$')


class InputsNotConfigured(RuntimeError):
    pass


class DocumentNotFound(LookupError):
    pass


class DocumentNotReady(RuntimeError):
    pass


def _blob():
    try:
        from . import blob
    except ImportError as exc:
        raise InputsNotConfigured('services.blob is not available yet') from exc
    if not hasattr(blob, 'load_document') or not hasattr(blob, 'load_upload'):
        raise InputsNotConfigured('services.blob has no load_document/load_upload')
    return blob


def load_document_input(document_id: str) -> DocumentInput:
    if not _DOCUMENT_ID.fullmatch(document_id):
        raise DocumentNotFound(document_id)
    blob = _blob()
    try:
        from azure.core.exceptions import AzureError, ResourceNotFoundError
    except ImportError as exc:
        raise InputsNotConfigured('azure-core is not installed') from exc

    try:
        result = blob.load_document(document_id)
    except ResourceNotFoundError:
        raise DocumentNotFound(document_id) from None
    except getattr(blob, 'BlobNotConfigured', RuntimeError) as exc:
        raise InputsNotConfigured(str(exc)) from exc
    except (AzureError, ValueError) as exc:
        raise DocumentNotFound(document_id) from exc

    pages = []
    for raw in result.get('pages') or []:
        image = None
        if raw.get('image_ref'):
            try:
                image = blob.load_upload(raw['image_ref'])
            except (ResourceNotFoundError, ValueError):
                image = None
        pages.append(PageInput(
            file_id=str(raw.get('file_id') or f"{document_id}_p{raw.get('page', len(pages) + 1):02d}"),
            page=int(raw.get('page') or len(pages) + 1),
            image=image,
            ocr_input=raw.get('ocr_input') if isinstance(raw.get('ocr_input'), dict) else None,
        ))
    if not pages or not any(page.image or page.ocr_input for page in pages):
        raise DocumentNotReady(document_id)
    return DocumentInput(document_id=document_id, pages=pages)
