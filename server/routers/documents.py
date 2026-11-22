from io import BytesIO
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

from ..services.blob import BlobNotConfigured, save_upload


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
            width, height = image.size
            converted = image.convert('RGB')
            output = BytesIO()
            converted.save(output, format='JPEG', quality=90)
    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(status_code=415, detail='JPG 또는 PNG 이미지만 보낼 수 있습니다.') from None
    return output.getvalue(), width, height


@router.post('')
async def create_document(
    files: Annotated[list[UploadFile] | None, File()] = None,
    document_type: Annotated[str | None, Form()] = None,
) -> dict:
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
        validated.append(_jpeg_and_size(data))

    document_id = str(uuid4())
    pages = []
    try:
        for page, (data, width, height) in enumerate(validated, start=1):
            image_ref = save_upload(document_id, page, data, 'image/jpeg')
            pages.append({
                'file_id': f'{document_id}_p{page:02d}',
                'page': page,
                'image_ref': image_ref,
                'width_px': width,
                'height_px': height,
            })
    except BlobNotConfigured:
        raise HTTPException(status_code=503, detail='이미지 저장소가 설정되지 않았습니다.') from None

    # TODO(소윤언니): load_upload로 이미지를 읽어 OCR → DocumentEvidence v2.0으로 응답
    return {
        'document_id': document_id,
        'document_type': document_type,
        'pages': pages,
    }
