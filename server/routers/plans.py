import logging
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from ..schemas.visit_plan import ApiError, VisitPlan
from ..services.plan_builder import build_plan
from ..services.plan_inputs import (
    DocumentNotFound, DocumentNotReady, InputsNotConfigured, load_document_input,
)
from ..services.plan_repository import (
    PlanNotFoundError, PlanRepositoryError, PlanStoreNotConfigured, get_plan, save_plan,
)
from ..services.vision import VisionFailed, VisionNotConfigured, create_client, interpret_document


logger = logging.getLogger(__name__)
router = APIRouter(prefix='/api/plans', tags=['plans'])
MAX_DOCUMENTS = 10
# 배포 TPM(분당 토큰)과 RPM이 낮아서 동시에 2건까지만 부른다.
VISION_CONCURRENCY = 2


class CreatePlanRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    document_ids: list[str] = Field(min_length=1, max_length=MAX_DOCUMENTS)


@router.post(
    '',
    response_model=VisitPlan,
    response_model_exclude_unset=True,
    responses={code: {'model': ApiError} for code in (401, 404, 409, 502, 503)},
)
def create_plan(request: CreatePlanRequest) -> VisitPlan:
    document_ids = list(dict.fromkeys(request.document_ids))
    started = time.perf_counter()

    try:
        documents = [load_document_input(document_id) for document_id in document_ids]
    except DocumentNotFound:
        raise HTTPException(status_code=404, detail='안내문 인식 결과를 찾을 수 없습니다.') from None
    except DocumentNotReady:
        raise HTTPException(status_code=409, detail='안내문 인식이 아직 끝나지 않았습니다.') from None
    except InputsNotConfigured:
        raise HTTPException(status_code=503, detail='문서 저장소 설정이 필요합니다.') from None

    try:
        client = create_client()
        with ThreadPoolExecutor(max_workers=VISION_CONCURRENCY) as pool:
            results = list(pool.map(lambda document: interpret_document(document, client), documents))
    except VisionNotConfigured:
        raise HTTPException(status_code=503, detail='안내문 해석 설정이 필요합니다.') from None
    except VisionFailed:
        raise HTTPException(status_code=502, detail='안내문 내용을 해석하지 못했습니다. 잠시 후 다시 보내 주세요.') from None

    plan = build_plan(
        plan_id=str(uuid4()),
        results=results,
        page_counts=[len(document.pages) for document in documents],
        file_ids=[[page.file_id for page in document.pages] for document in documents],
    )

    try:
        save_plan(plan)
    except PlanStoreNotConfigured:
        # 로컬 개발: 저장소 없이 결과만 돌려준다. 이 경우 GET /api/plans/{id}로는 다시 읽을 수 없다.
        logger.warning('Plan store not configured; plan_id=%s was not saved', plan.document_id)
    except Exception as exc:
        logger.error('Plan save failed plan_id=%s error=%s', plan.document_id, type(exc).__name__)
        raise HTTPException(status_code=503, detail='결과를 저장하지 못했습니다.') from None

    logger.info(
        'Plan created plan_id=%s documents=%d seconds=%.2f tokens=%s',
        plan.document_id, len(documents), time.perf_counter() - started,
        sum(result.usage.get('total_tokens') or 0 for result in results),
    )
    return plan


@router.get(
    '/{plan_id}',
    response_model=VisitPlan,
    response_model_exclude_unset=True,
    responses={code: {'model': ApiError} for code in (401, 404, 500)},
)
def read_plan(plan_id: str) -> VisitPlan:
    try:
        return get_plan(plan_id)
    except PlanNotFoundError:
        raise HTTPException(status_code=404, detail='결과를 찾을 수 없습니다.') from None
    except PlanRepositoryError:
        raise HTTPException(status_code=500, detail='결과를 불러오지 못했습니다.') from None
