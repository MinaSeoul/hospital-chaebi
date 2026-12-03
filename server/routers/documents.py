from io import BytesIO
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Path, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from azure.core.exceptions import AzureError, ResourceNotFoundError
from fastapi.responses import JSONResponse, Response
from pydantic import WithJsonSchema
from starlette.concurrency import run_in_threadpool

from ..services.blob import (
    BlobNotConfigured, DocumentRequestInProgress, claim_document_request, failed_pages, finalize_document,
    load_document, load_page_checkpoint,
)
from ..services.document_analysis import analyze_document
from ..services.document_intelligence import OcrNotConfigured, layout_settings
from ..services.document_images import (
    DocumentImageInvalid, DocumentImageNotFound, load_document_image,
)
from ..services.device_access import current_device_hash, check_document_access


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
            # Preserve fine text and colored pen marks while still stripping source metadata.
            converted.save(output, format='JPEG', quality=96, subsampling=0)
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
    device_hash: str | None = Depends(current_device_hash),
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
    released = False
    try:
        layout_settings()
        claim = await run_in_threadpool(claim_document_request, validated, document_type, device_hash)
        document_id, result = claim
        if result is None:
            def persist(value):
                nonlocal released
                released = finalize_document(claim, value)
            try:
                # 이전에 일시적으로 실패한 적이 있을 때만 이미 읽은 페이지를 불러온다.
                retrying = await run_in_threadpool(claim.failed_attempts)
                reuse = await run_in_threadpool(load_page_checkpoint, document_id) if retrying else {}
                result = await analyze_document(document_id, document_type, validated,
                    before_ocr=claim.start, persist=persist, reuse_pages=reuse)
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
    failures = failed_pages(result)
    timed_out = any(item['code'] == 'ocr_timeout' for item in failures)
    if released:
        # 일시적 실패: 같은 사진을 다시 보내면 읽지 못한 페이지만 다시 읽는다.
        return JSONResponse(status_code=504 if timed_out else 502, content={
            'error_code': 'ocr_timeout' if timed_out else 'ocr_failed',
            'message': '안내문을 다 읽지 못했어요. 다시 보내면 읽지 못한 부분만 다시 읽어요.',
            'detail': {'document_id': document_id, 'operation_id': claim.operation_id,
                       'state': 'retryable', 'retryable': True, 'failed_pages': failures},
        })
    if result['processing_status'] == 'failed':
        return JSONResponse(status_code=504 if timed_out else 502, content={
            'error_code': 'ocr_timeout' if timed_out else 'ocr_failed',
            'message': '안내문을 읽지 못했어요. 사진을 다시 찍어 보내 주세요.',
            'detail': {'document_id': document_id, 'failed_pages': failures},
        })
    return result


@router.get('/{document_id}')
async def read_document(document_id: str, device_hash: str | None = Depends(current_device_hash)) -> dict:
    try:
        await run_in_threadpool(check_document_access, document_id, device_hash)
        return await run_in_threadpool(load_document, document_id)
    except (ValueError, ResourceNotFoundError):
        raise HTTPException(status_code=404, detail='결과를 찾을 수 없습니다.') from None
    except (BlobNotConfigured, AzureError):
        raise HTTPException(status_code=503, detail='문서 저장소에 연결하지 못했습니다.') from None


@router.get(
    '/{document_id}/pages/{page}/image',
    response_class=Response,
    responses={
        200: {'content': {'image/jpeg': {'schema': {'type': 'string', 'format': 'binary'}}}},
        401: {'description': '인증 필요'},
        404: {'description': '문서 또는 사진 없음'},
        410: {'description': '기존 문서 보관 기간 만료'},
        503: {'description': '저장소 또는 저장된 사진 정보 오류'},
    },
)
async def read_document_image(document_id: str, page: Annotated[int, Path(ge=1, le=10)],
                              device_hash: str | None = Depends(current_device_hash)) -> Response:
    headers = {'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'}
    try:
        await run_in_threadpool(check_document_access, document_id, device_hash)
        data = await run_in_threadpool(load_document_image, document_id, page)
    except HTTPException as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail,
                            headers={**(exc.headers or {}), **headers}) from None
    except (DocumentImageNotFound, ResourceNotFoundError):
        raise HTTPException(status_code=404, detail='결과를 찾을 수 없습니다.', headers=headers) from None
    except (BlobNotConfigured, AzureError, DocumentImageInvalid):
        raise HTTPException(status_code=503, detail='가린 안내문 사진을 불러오지 못했습니다.', headers=headers) from None
    return Response(content=data, media_type='image/jpeg', headers=headers)
