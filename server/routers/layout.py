import asyncio

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..services.guide_layout import MAX_ITEMS, GuideLayoutError, LayoutItem, arrange


router = APIRouter(prefix='/api/guide-layout', tags=['guide-layout'])
TIMEOUT_SECONDS = 30


class LayoutItemRequest(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    category: str = Field('other', max_length=32)
    text: str
    condition: str | None = None


class LayoutRequest(BaseModel):
    items: list[LayoutItemRequest] = Field(json_schema_extra={'maxItems': MAX_ITEMS})


class MarkResponse(BaseModel):
    id: str
    # 묶음 이모지와 다른 세부 이모지. 없으면 빈 문자열
    emoji: str
    prohibited: bool
    # 로즈색으로 칠할 원문 속 낱말
    keywords: list[str]


class GroupResponse(BaseModel):
    title: str
    emoji: str
    prohibited: bool
    item_ids: list[str]


class LayoutResponse(BaseModel):
    # 검사를 통과하지 못하면 null. 앱은 종류별 묶음으로 보여 준다.
    groups: list[GroupResponse] | None
    items: list[MarkResponse] | None
    cached: bool


@router.post('', response_model=LayoutResponse)
async def create_guide_layout(body: LayoutRequest):
    items = [LayoutItem(i.id, i.category, i.text, i.condition) for i in body.items]
    try:
        try:
            layout, cached = await asyncio.wait_for(asyncio.to_thread(arrange, items), timeout=TIMEOUT_SECONDS)
        except TimeoutError:
            raise GuideLayoutError(504, 'layout_timeout', '안내를 배치하는 데 시간이 오래 걸려요.') from None
    except GuideLayoutError as error:
        return JSONResponse(status_code=error.status_code, content={
            'error_code': error.code, 'message': error.message, 'detail': None,
        })
    if layout is None:
        return LayoutResponse(groups=None, items=None, cached=cached)
    return LayoutResponse(
        groups=[GroupResponse(title=g.title, emoji=g.emoji, prohibited=g.prohibited, item_ids=list(g.item_ids))
                for g in layout.groups],
        items=[MarkResponse(id=k, emoji=m.mark.emoji if m.mark else '', prohibited=bool(m.mark and m.mark.prohibited),
                            keywords=list(m.keywords)) for k, m in layout.items.items()],
        cached=cached,
    )
