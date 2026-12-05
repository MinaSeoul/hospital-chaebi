import asyncio

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..services.guide_layout import MAX_ITEMS, GuideLayoutError, LayoutItem, arrange


router = APIRouter(prefix='/api/guide-layout', tags=['guide-layout'])
TIMEOUT_SECONDS = 55


class LayoutItemRequest(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    category: str = Field('other', max_length=32)
    text: str
    condition: str | None = None


class LayoutRequest(BaseModel):
    items: list[LayoutItemRequest] = Field(json_schema_extra={'maxItems': MAX_ITEMS})


class UnitResponse(BaseModel):
    # 조각 id(‘안내id#번호’)
    id: str
    item_id: str
    index: int
    count: int
    # 원문에서 잘라 낸 글자 그대로
    text: str
    # 묶음 이모지와 다른 조각 이모지. 없으면 빈 문자열
    emoji: str
    prohibited: bool
    # 로즈색으로 칠할 원문 속 낱말
    keywords: list[str]
    # 환자가 할 일이 없는 설명
    info: bool
    # 병원에 가져갈 물건(준비물). 앱은 이 조각에만 체크칸을 둔다
    bring: bool


class GroupResponse(BaseModel):
    title: str
    emoji: str
    prohibited: bool
    item_ids: list[str]


class LayoutResponse(BaseModel):
    # 검사를 통과하지 못하면 null. 앱은 종류별 묶음으로 보여 준다.
    groups: list[GroupResponse] | None
    units: list[UnitResponse] | None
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
        return LayoutResponse(groups=None, units=None, cached=cached)
    return LayoutResponse(
        groups=[GroupResponse(title=g.title, emoji=g.emoji, prohibited=g.prohibited, item_ids=list(g.item_ids))
                for g in layout.groups],
        units=[UnitResponse(id=k, item_id=u.item_id, index=u.index, count=u.count, text=u.text,
                            emoji=u.mark.emoji if u.mark else '', prohibited=bool(u.mark and u.mark.prohibited),
                            keywords=list(u.keywords), info=u.info, bring=u.bring) for k, u in layout.units.items()],
        cached=cached,
    )
