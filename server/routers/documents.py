from io import BytesIO
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from azure.core.exceptions import AzureError, ResourceNotFoundError
from fastapi.responses import JSONResponse
from pydantic import WithJsonSchema
from starlette.concurrency import run_in_threadpool

from ..services.blob import BlobNotConfigured, DocumentRequestInProgress, claim_document_request, load_document, publish_document
from ..services.document_analysis import analyze_document
from ..services.document_intelligence import OcrNotConfigured, layout_settings


router = APIRouter(prefix='/api/documents', tags=['documents'])
MAX_FILES = 10
MAX_FILE_BYTES = 10 * 1024 * 1024
ALLOWED_CONTENT_TYPES = {'image/jpeg', 'image/png'}
ALLOWED_FORMATS = {'JPEG', 'PNG'}


def _jpeg_and_size(data: bytes) -> tuple[bytes, int, int]:
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format not in ALLOWED_FORMATS:
                raise HTTPException(status_code=415, detail='JPG 또는 PNG 이미지만 보낼 수 있습니다.')
            converted = ImageOps.exif_transpose(image).convert('RGB')
            width, height = converted.size
            output = BytesIO()
            converted.save(output, format='JPEG', quality=90)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(status_code=415, detail='JPG 또는 PNG 이미지만 보낼 수 있습니다.') from None
    return output.getvalue(), width, height


@router.post('')
async def create_document(
    files: Annotated[
        list[UploadFile] | None, File(),
        WithJsonSchema({'type': 'array', 'items': {'type': 'string', 'format': 'binary'}}),
    ] = None,
    document_type: Annotated[str | None, Form()] = None,
):
    if not files:
        raise HTTPException(status_code=400, detail='사진을 한 장 이상 보내 주세요.')
    if len(files) > MAX_FILES:
        raise HTTPException(status_code=400, detail='사진은 최대 10장까지 보낼 수 있습니다.')

    validated: list[tuple[bytes, int, int]] = []
    for upload in files:
        if upload.content_type not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(status_code=415, detail='JPG 또는 PNG 이미지만 보낼 수 있습니다.')
        data = await upload.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(status_code=413, detail='사진 한 장은 10MB 이하여야 합니다.')
        validated.append(await run_in_threadpool(_jpeg_and_size, data))

    claim = None
    try:
        layout_settings()
        claim = await run_in_threadpool(claim_document_request, validated, document_type)
        document_id, result = claim
        if result is None:
            try:
                result = await analyze_document(document_id, document_type, validated,
                    before_ocr=claim.start, persist=lambda value: publish_document(claim, value))
            except Exception:
                try:
                    await run_in_threadpool(claim.failed)
                except AzureError:
                    pass  # durable calling record still prohibits AI replay
                raise
    except DocumentRequestInProgress:
        raise HTTPException(status_code=409, detail='이 안내문은 처리 중이거나 이전 요청 확인이 필요합니다.') from None
    except (BlobNotConfigured, OcrNotConfigured):
        raise HTTPException(status_code=503, detail='문서 인식 또는 저장소 설정이 필요합니다.') from None
    except AzureError:
        raise HTTPException(status_code=503, detail='문서 저장소에 연결하지 못했습니다.') from None
    if result['processing_status'] == 'failed':
        timed_out = any(page['error']['code'] == 'ocr_timeout' for page in result['pages'])
        return JSONResponse(status_code=504 if timed_out else 502, content={
            'error_code': 'ocr_timeout' if timed_out else 'ocr_failed',
            'message': '안내문을 읽지 못했습니다. 잠시 후 다시 보내 주세요.',
            'detail': {'document_id': document_id},
        })
    return result


@router.get('/{document_id}')
async def read_document(document_id: str) -> dict:
    try:
        return await run_in_threadpool(load_document, document_id)
    except (ValueError, ResourceNotFoundError):
        raise HTTPException(status_code=404, detail='문서 인식 결과를 찾을 수 없습니다.') from None
    except (BlobNotConfigured, AzureError):
        raise HTTPException(status_code=503, detail='문서 저장소에 연결하지 못했습니다.') from None
