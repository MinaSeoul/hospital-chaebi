import os
import re
import hashlib
import json
from uuid import UUID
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


class PlanRequestInProgress(RuntimeError):
    """Pending/failed attempts require reconciliation before any paid retry."""


def _results_container():
    connection_string = os.environ.get('BLOB_CONNECTION_STRING', '')
    if not connection_string:
        raise PlanStoreNotConfigured('BLOB_CONNECTION_STRING is not configured')
    from azure.storage.blob import BlobServiceClient

    return BlobServiceClient.from_connection_string(
        connection_string, connection_timeout=5, read_timeout=10, retry_total=0,
    ).get_container_client(RESULTS_CONTAINER)


def claim_plan_request(document_ids: list[str], device_hash: str | None = None):
    from .operations import acquire
    from .plan_builder import HOSPITAL_MERGE_POLICY
    from .vision import OUTPUT_SCHEMA, SYSTEM_PROMPT, deployment_name
    identity = json.dumps({
        'documents': document_ids, 'deployment': deployment_name(),
        'endpoint': os.environ.get('AZURE_OPENAI_ENDPOINT', '').rstrip('/'),
        'prompt': SYSTEM_PROMPT, 'schema': OUTPUT_SCHEMA,
        'policy': 'source-validation-1',
    }, sort_keys=True, ensure_ascii=False).encode('utf-8')
    digest = hashlib.sha256(identity).hexdigest()
    plan_id = str(UUID(bytes=bytes.fromhex(digest)[:16], version=4))
    from .device_access import bind_result_owner
    bind_result_owner(_results_container(), 'plan', plan_id, device_hash)
    def read():
        try:
            return get_plan(plan_id)
        except PlanNotFoundError:
            return None
    def publish(payload):
        plan = VisitPlan.model_validate_json(json.dumps(payload))
        if plan.document_id != plan_id:
            raise PlanRepositoryError('Invalid staged plan identity')
        save_plan(plan)
        return plan
    return acquire(_results_container(), 'plan', digest, plan_id, read, publish, f'requests/{digest}.json',
                   required_result_policy=HOSPITAL_MERGE_POLICY if len(set(document_ids)) > 1 else None)


def _blob_name(plan_id: str) -> str:
    return f'plans/{plan_id}.json'


def save_plan(plan: VisitPlan) -> None:
    """결과를 불변 저장한다. 논리 만료는 journal, 물리 삭제는 별도 운영 정책이다."""
    from azure.storage.blob import ContentSettings

    if not _PLAN_ID.fullmatch(plan.document_id):
        raise PlanRepositoryError('Unexpected plan id format')
    from .retention import retain_sources
    retain_sources(plan)
    from azure.core.exceptions import ResourceExistsError
    try:
        _results_container().upload_blob(
            name=_blob_name(plan.document_id),
            data=plan.model_dump_json(exclude_unset=True).encode('utf-8'), overwrite=False,
            content_settings=ContentSettings(content_type='application/json; charset=utf-8'))
    except ResourceExistsError:
        if get_plan(plan.document_id) != plan:
            raise PlanRepositoryError('Stored plan differs from staged result') from None


def _load_example(plan_id: str) -> VisitPlan | None:
    # 배포 패키지에서 파일 위치가 달라지면 환경변수로 지정한다.
    example_path = Path(os.environ.get('PLAN_EXAMPLE_PATH') or DEFAULT_EXAMPLE_PATH)
    try:
        plan = VisitPlan.model_validate_json(example_path.read_bytes())
    except (OSError, ValidationError) as exc:
        raise PlanRepositoryError('Unable to load the example plan') from exc
    return plan if plan.document_id == plan_id else None


def get_plan(plan_id: str) -> VisitPlan:
    if not _PLAN_ID.fullmatch(plan_id):
        example = _load_example(plan_id)
        if example is not None:
            return example
        raise PlanNotFoundError

    try:
        from azure.core.exceptions import AzureError, ResourceNotFoundError
        from .operations import check_result_retention
        container = _results_container()
        check_result_retention(container, 'plan', plan_id)
        data = container.download_blob(_blob_name(plan_id)).readall()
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
