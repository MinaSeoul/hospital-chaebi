from fastapi import APIRouter, HTTPException

from ..schemas.visit_plan import ApiError, VisitPlan
from ..services.plan_repository import PlanNotFoundError, PlanRepositoryError, get_plan


router = APIRouter(prefix='/api/plans', tags=['plans'])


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
