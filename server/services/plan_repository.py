import os
from pathlib import Path

from pydantic import ValidationError

from ..schemas.visit_plan import VisitPlan


DEFAULT_EXAMPLE_PATH = (
    Path(__file__).resolve().parents[2]
    / 'schema/examples/EX_NORMAL_001_v1_final_evidence_review.json'
)


class PlanNotFoundError(Exception):
    pass


class PlanRepositoryError(Exception):
    pass


def get_plan(plan_id: str) -> VisitPlan:
    # 배포 패키지에서 파일 위치가 달라지면 환경변수로 지정한다.
    example_path = Path(os.environ.get('PLAN_EXAMPLE_PATH') or DEFAULT_EXAMPLE_PATH)
    try:
        plan = VisitPlan.model_validate_json(example_path.read_bytes())
    except (OSError, ValidationError) as exc:
        raise PlanRepositoryError('Unable to load the example plan') from exc

    # 요청 ID를 파일 경로에 사용하지 않는다.
    if plan.document_id != plan_id:
        raise PlanNotFoundError
    return plan
