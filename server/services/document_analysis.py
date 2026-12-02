import asyncio
import logging

from azure.core.exceptions import AzureError

from .blob import save_document, save_upload
from .document_intelligence import analyze_layout, error_details, layout_settings, user_error
from .layout_ocr import prepare_layout_input
from .ocr_recheck import recheck_pages


OCR_TIMEOUT_SECONDS = 60
OCR_CONCURRENCY = 2
logger = logging.getLogger(__name__)


async def analyze_document(
    document_id: str, document_type: str | None,
    images: list[tuple[bytes, int, int]],
    *, before_ocr=None, persist=None, reuse_pages: dict[int, dict] | None = None,
) -> dict:
    layout_settings()
    pages = []
    for number, (_data, width, height) in enumerate(images, start=1):
        pages.append({
            'file_id': f'{document_id}_p{number:02d}', 'page': number,
            'image_ref': None, 'width_px': width, 'height_px': height,
            'processing_status': 'failed', 'ocr_input': None, 'error': None,
        })

    # 저장된 이미지와 OCR 입력의 픽셀을 일치시킨다.
    for page, (data, _width, _height) in zip(pages, images):
        page['image_ref'] = await asyncio.to_thread(
            save_upload, document_id, page['page'], data, 'image/jpeg',
        )

    # 이전 시도에서 이미 읽은 페이지는 같은 이미지일 때만 그대로 쓰고 다시 읽지 않는다.
    for page in pages:
        previous = (reuse_pages or {}).get(page['page'])
        if previous and all(previous.get(key) == page[key]
                            for key in ('file_id', 'image_ref', 'width_px', 'height_px')):
            page.update(processing_status=previous['processing_status'],
                        ocr_input=previous['ocr_input'], error=None)
    pending = [(page, data) for page, (data, _, _) in zip(pages, images) if page['ocr_input'] is None]

    if before_ocr is not None and pending:
        await asyncio.to_thread(before_ocr)
    semaphore = asyncio.Semaphore(OCR_CONCURRENCY)

    async def read_page(page: dict, data: bytes) -> None:
        async with semaphore:
            try:
                raw = await analyze_layout(data)
                prepared = prepare_layout_input(
                    raw, document_id=document_id, file_id=page['file_id'],
                    image_ref=page['image_ref'], page_number=page['page'],
                )
                if (prepared['image']['width_px'], prepared['image']['height_px']) != (
                    page['width_px'], page['height_px'],
                ):
                    raise ValueError('OCR image dimensions do not match the upload')
                page['ocr_input'] = prepared
                page['processing_status'] = prepared['processing_status']
            except AzureError as error:
                details = error_details(error)
                logger.warning(
                    'OCR failed document_id=%s page=%s error_type=%s http_status=%s azure_code=%s request_id=%s',
                    document_id, page['page'], details['error_type'], details['http_status'],
                    details['azure_code'], details['request_id'],
                )
                page['error'] = user_error(error)
            except ValueError:
                page['error'] = {'code': 'invalid_ocr_result', 'message': '문서 인식 결과를 확인하지 못했습니다.'}

    try:
        async with asyncio.timeout(OCR_TIMEOUT_SECONDS):
            async with asyncio.TaskGroup() as group:
                for page, data in pending:
                    group.create_task(read_page(page, data))
            await recheck_pages([(data, page['ocr_input']) for page, data in pending])
    except TimeoutError:
        for page in pages:
            if page['ocr_input'] is None and page['error'] is None:
                page['error'] = {'code': 'ocr_timeout', 'message': '문서 인식 시간이 초과되었습니다.'}

    succeeded = sum(page['ocr_input'] is not None for page in pages)
    status = 'succeeded'
    if not succeeded:
        status = 'failed'
    elif any(page['processing_status'] != 'succeeded' for page in pages):
        status = 'partial'
    result = {
        'document_id': document_id, 'document_type': document_type,
        'processing_status': status,
        'needs_review': any(
            page['error'] is not None or page['ocr_input']['quality']['needs_review']
            for page in pages
        ),
        'pages': pages,
    }
    await asyncio.to_thread(persist or save_document, result)
    return result
