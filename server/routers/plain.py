import asyncio

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..services.plain_guide import MAX_ITEMS, GuideItem, PlainGuideError, simplify


router = APIRouter(prefix='/api/plain-guides', tags=['plain-guides'])
TIMEOUT_SECONDS = 30


class PlainItemRequest(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    category: str = Field('other', max_length=32)
    text: str
    condition: str | None = None
    protected_terms: list[str] = Field(default_factory=list)


class PlainRequest(BaseModel):
    items: list[PlainItemRequest] = Field(json_schema_extra={'maxItems': MAX_ITEMS})


class PlainItemResponse(BaseModel):
    id: str
    plain_text: str | None
    reason: str | None


class PlainResponse(BaseModel):
    items: list[PlainItemResponse]
    cached: int


@router.post('', response_model=PlainResponse)
async def create_plain_guides(body: PlainRequest):
    items = [GuideItem(i.id, i.category, i.text, i.condition, tuple(i.protected_terms)) for i in body.items]
    try:
        try:
            results, cached = await asyncio.wait_for(asyncio.to_thread(simplify, items), timeout=TIMEOUT_SECONDS)
        except TimeoutError:
            raise PlainGuideError(504, 'plain_timeout', '쉬운 설명을 만드는 데 시간이 오래 걸려요. 원문을 확인해 주세요.') from None
    except PlainGuideError as error:
        return JSONResponse(status_code=error.status_code, content={
            'error_code': error.code, 'message': error.message, 'detail': None,
        })
    return PlainResponse(items=[PlainItemResponse(id=r.id, plain_text=r.plain_text, reason=r.reason)
                                for r in results], cached=cached)
