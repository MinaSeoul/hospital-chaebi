"""POST /api/plans의 입력: document_id로 OCR 결과(DocumentEvidence)와 가린 이미지를 읽는다.

OCR 결과 저장(save_document)과 읽기(load_document, load_upload)는 OCR 팀의
services/blob.py를 재사용한다. 실패 페이지나 누락된 이미지는 조용히 생략하지 않는다.
"""
from uuid import UUID

from .vision import DocumentInput, PageInput, ocr_requires_page_review


class InputsNotConfigured(RuntimeError):
    pass


class DocumentNotFound(LookupError):
    pass


class DocumentNotReady(RuntimeError):
    pass


class DocumentOcrFailed(DocumentNotReady):
    """OCR이 끝났지만 읽지 못한 페이지가 있다. 기다려도 바뀌지 않으므로 '아직'으로 안내하지 않는다."""


class InputsUnavailable(RuntimeError):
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
    try:
        valid_id = str(UUID(document_id)) == document_id
    except (ValueError, TypeError, AttributeError):
        valid_id = False
    if not valid_id:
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
    except ValueError as exc:
        raise DocumentNotFound(document_id) from exc
    except AzureError as exc:
        raise InputsUnavailable('Document storage unavailable') from exc

    if not isinstance(result, dict) or result.get('document_id') != document_id:
        raise DocumentNotReady(document_id)
    if result.get('processing_status') == 'failed':
        raise DocumentOcrFailed(document_id)
    if result.get('processing_status') not in {'succeeded', 'partial'}:
        raise DocumentNotReady(document_id)

    raw_pages = result.get('pages')
    if not isinstance(raw_pages, list):
        raise DocumentNotReady(document_id)
    pages = []
    missing_pages = []
    for expected, raw in enumerate(raw_pages, start=1):
        if isinstance(raw, dict) and raw.get('error'):
            # 끝내 읽지 못한 페이지는 빼고, 읽은 페이지만으로 일정을 만든다.
            if raw.get('page') != expected:
                raise DocumentNotReady(document_id)
            missing_pages.append(expected)
            continue
        if not isinstance(raw, dict) or raw.get('processing_status') not in {'succeeded', 'partial'}:
            raise DocumentNotReady(document_id)
        ocr_input = raw.get('ocr_input')
        if not isinstance(ocr_input, dict):
            raise DocumentNotReady(document_id)
        image = None
        if raw.get('image_ref'):
            try:
                image = blob.load_upload(raw['image_ref'])
            except (ResourceNotFoundError, ValueError):
                raise DocumentNotReady(document_id) from None
            except getattr(blob, 'BlobNotConfigured', RuntimeError) as exc:
                raise InputsNotConfigured('Image storage not configured') from exc
            except AzureError as exc:
                raise InputsUnavailable('Image storage unavailable') from exc
        if not isinstance(image, bytes) or not image:
            raise DocumentNotReady(document_id)
        number = raw.get('page')
        identity = ocr_input.get('image') or {}
        if not isinstance(identity, dict):
            raise DocumentNotReady(document_id)
        if (type(number) is not int or number != expected
                or ocr_input.get('document_id') != document_id
                or identity.get('file_id') != raw.get('file_id')
                or identity.get('page') != number
                or identity.get('ref') != raw.get('image_ref')):
            raise DocumentNotReady(document_id)
        pages.append(PageInput(
            file_id=str(raw.get('file_id') or f"{document_id}_p{number:02d}"),
            # 빠진 페이지가 있어도 근거의 페이지 번호가 document.pages 순서와 맞도록 다시 매긴다.
            page=len(pages) + 1,
            image=image,
            ocr_input=ocr_input,
            needs_review=(raw['processing_status'] == 'partial' or ocr_requires_page_review(ocr_input)),
        ))
    if not pages:
        raise DocumentOcrFailed(document_id)
    if not any(page.image or page.ocr_input for page in pages):
        raise DocumentNotReady(document_id)
    return DocumentInput(document_id=document_id, pages=pages, missing_pages=missing_pages)
