import os
import re
from pathlib import Path

from pydantic import ValidationError

from ..schemas.visit_plan import VisitPlan


DEFAULT_EXAMPLE_PATH = (
    Path(__file__).resolve().parents[2]
    / 'schema/examples/EX_NORMAL_001_v1_final_evidence_review.json'
)
RESULTS_CONTAINER = 'results'
# 생성된 계획 ID는 uuid4. 요청 ID를 그대로 경로에 쓰지 않도록 형식을 먼저 확인한다.
_PLAN_ID = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$')


class PlanNotFoundError(Exception):
    pass


class PlanRepositoryError(Exception):
    pass


class PlanStoreNotConfigured(RuntimeError):
    pass


def _results_container():
    connection_string = os.environ.get('BLOB_CONNECTION_STRING', '')
    if not connection_string:
        raise PlanStoreNotConfigured('BLOB_CONNECTION_STRING is not configured')
    from azure.storage.blob import BlobServiceClient

    return BlobServiceClient.from_connection_string(connection_string).get_container_client(RESULTS_CONTAINER)


def _blob_name(plan_id: str) -> str:
    return f'plans/{plan_id}.json'


def save_plan(plan: VisitPlan) -> None:
    """결과를 Blob results에 저장한다 (수명 주기 규칙으로 7일 뒤 자동 삭제)."""
    from azure.storage.blob import ContentSettings

    if not _PLAN_ID.fullmatch(plan.document_id):
        raise PlanRepositoryError('Unexpected plan id format')
    _results_container().upload_blob(
        name=_blob_name(plan.document_id),
        data=plan.model_dump_json(exclude_unset=True).encode('utf-8'),
        overwrite=False,
        content_settings=ContentSettings(content_type='application/json; charset=utf-8'),
    )


def _load_example(plan_id: str) -> VisitPlan | None:
    # 배포 패키지에서 파일 위치가 달라지면 환경변수로 지정한다.
    example_path = Path(os.environ.get('PLAN_EXAMPLE_PATH') or DEFAULT_EXAMPLE_PATH)
    try:
        plan = VisitPlan.model_validate_json(example_path.read_bytes())
    except (OSError, ValidationError) as exc:
        raise PlanRepositoryError('Unable to load the example plan') from exc
    return plan if plan.document_id == plan_id else None


def get_plan(plan_id: str) -> VisitPlan:
    example = _load_example(plan_id)
    if example is not None:
        return example
    if not _PLAN_ID.fullmatch(plan_id):
        raise PlanNotFoundError

    try:
        from azure.core.exceptions import AzureError, ResourceNotFoundError
        data = _results_container().download_blob(_blob_name(plan_id)).readall()
    except PlanStoreNotConfigured:
        raise PlanNotFoundError from None
    except ResourceNotFoundError:
        raise PlanNotFoundError from None
    except AzureError as exc:
        raise PlanRepositoryError('Unable to load the plan') from exc
    try:
        return VisitPlan.model_validate_json(data)
    except ValidationError as exc:
        raise PlanRepositoryError('Stored plan does not match the contract') from exc
