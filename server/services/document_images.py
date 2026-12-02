from uuid import UUID

from .blob import load_document, load_upload


class DocumentImageNotFound(LookupError):
    pass


class DocumentImageInvalid(RuntimeError):
    pass


def load_document_image(document_id: str, page: int) -> bytes:
    try:
        valid_id = str(UUID(document_id)) == document_id
    except (ValueError, TypeError, AttributeError):
        valid_id = False
    if not valid_id or type(page) is not int or not 1 <= page <= 10:
        raise DocumentImageNotFound

    try:
        document = load_document(document_id)
    except ValueError:
        raise DocumentImageInvalid from None
    if not isinstance(document, dict) or document.get('document_id') != document_id:
        raise DocumentImageInvalid
    pages = document.get('pages')
    if not isinstance(pages, list) or not 1 <= len(pages) <= 10:
        raise DocumentImageInvalid
    if any(not isinstance(item, dict) or type(item.get('page')) is not int
           or item['page'] != number for number, item in enumerate(pages, 1)):
        raise DocumentImageInvalid
    if page > len(pages):
        raise DocumentImageNotFound

    item = pages[page - 1]
    image_ref = f'uploads/{document_id}/p{page:02d}.jpg'
    if item.get('file_id') != f'{document_id}_p{page:02d}' or item.get('image_ref') != image_ref:
        raise DocumentImageInvalid
    # load_document와 load_upload가 같은 문서의 기존 만료 검사를 수행한다.
    data = load_upload(image_ref)
    if not isinstance(data, bytes) or not data.startswith(b'\xff\xd8\xff'):
        raise DocumentImageInvalid
    return data
