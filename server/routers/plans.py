import logging
import os
import time
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from azure.core.exceptions import AzureError

from ..schemas.visit_plan import ApiError, VisitPlan
from ..services.plan_builder import build_plan, HospitalMergeError, HOSPITAL_MERGE_POLICY
from ..services.operations import OperationError
from ..services.plan_inputs import (
    DocumentNotFound, DocumentNotReady, DocumentOcrFailed, InputsNotConfigured, InputsUnavailable,
    load_document_input,
)
from ..services.plan_repository import (
    PlanNotFoundError, PlanRepositoryError, PlanStoreNotConfigured, get_plan, save_plan,
    PlanRequestInProgress, claim_plan_request,
)
from ..services.vision import VisionFailed, VisionNotConfigured, create_client, interpret_document
from ..services.vision_cache import load_cached_result, save_cached_result


logger = logging.getLogger(__name__)
router = APIRouter(prefix='/api/plans', tags=['plans'])
MAX_DOCUMENTS = 10
# 배포 TPM(분당 토큰)과 RPM이 낮아서 동시에 2건까지만 부른다.
VISION_CONCURRENCY = 2
_vision_slots = threading.BoundedSemaphore(VISION_CONCURRENCY)
REQUEST_BUDGET_SECONDS = 75
# 해석에 실패한 문서는 같은 묶음으로 다시 보내면 그 문서만 다시 해석한다. 첫 시도 포함 최대 3번.
MAX_VISION_ATTEMPTS = 3


def _log_failure(stage: str, exc: Exception) -> None:
    # Never log exception messages/tracebacks: SDK errors can contain credentials,
    # request URLs and document contents. Only fixed setting names may be emitted.
    missing = [name for name in (
        'BLOB_CONNECTION_STRING', 'AZURE_OPENAI_ENDPOINT',
        'AZURE_OPENAI_KEY', 'AZURE_OPENAI_DEPLOYMENT',
    ) if not os.environ.get(name, '').strip()]
    cause = exc.__cause__
    logger.error('Plan failed stage=%s error=%s cause=%s missing_settings=%s',
                 stage, type(exc).__name__, type(cause).__name__ if cause else 'none',
                 ','.join(missing) or 'none')


class VisionBusy(RuntimeError):
    pass


class PartialVisionFailure(RuntimeError):
    """일부(또는 전부) 문서의 해석이 실패했다. 성공한 문서의 결과는 이미 저장돼 있다."""
    def __init__(self, failures: dict[int, Exception]):
        super().__init__('vision failed for some documents')
        self.failures = failures


def _vision_code(exc: Exception) -> str:
    if isinstance(exc, FutureTimeout):
        return 'vision_timeout'
    if isinstance(exc, VisionBusy):
        return 'vision_busy'
    return 'vision_failed'


def _vision_failure_response(claim, failure: PartialVisionFailure, document_ids, called: bool) -> JSONResponse:
    failed = [{'position': index + 1, 'document_id': document_ids[index], 'code': _vision_code(exc)}
              for index, exc in sorted(failure.failures.items())]
    state, retryable = 'retryable', True
    try:
        if called and claim.failed_attempts() + 1 < MAX_VISION_ATTEMPTS:
            # 호출은 했지만 결과를 못 받았다. 다시 보내면 실패한 문서만 다시 해석하도록 열어 둔다.
            claim.release_for_retry(failed[0]['code'])
        else:
            claim.failed()  # 호출 전이면 다시 시도 가능, 시도를 다 쓰면 결과 불명으로 막는다
            if called:
                state, retryable = 'uncertain', False
    except AzureError as recovery_exc:
        _log_failure('record_failure', recovery_exc)
        state, retryable = 'uncertain', False
    codes = {item['code'] for item in failed}
    if 'vision_timeout' in codes:
        status, code, message = 504, 'upstream_timeout', '안내문 해석 시간이 초과되었습니다.'
    elif codes == {'vision_busy'}:
        status, code, message = 503, 'service_unavailable', '다른 안내문을 처리 중입니다. 잠시 후 다시 보내 주세요.'
    else:
        status, code, message = 502, 'upstream_failed', '안내문 내용을 해석하지 못했습니다.'
    if retryable and len(failed) < len(document_ids):
        message += ' 해석한 안내문은 저장해 두었어요. 다시 보내면 나머지만 해석해요.'
    return JSONResponse(status_code=status, content={
        'error_code': code, 'message': message,
        'detail': {'operation_id': claim.operation_id, 'state': state, 'retryable': retryable,
                   'failed_documents': failed},
    })


def _interpret_with_budget(document, client, deadline, start_calls):
    remaining = deadline - time.perf_counter()
    if remaining <= 0:
        raise FutureTimeout
    if not _vision_slots.acquire(blocking=False):
        raise VisionBusy
    try:
        bounded_client = client.with_options(timeout=remaining, max_retries=0)
        start_calls()
        result = interpret_document(document, bounded_client)
    finally:
        _vision_slots.release()
    # 다른 문서가 실패해도 이 문서는 다시 해석하지 않도록 바로 저장한다.
    save_cached_result(document, result)
    return result


class CreatePlanRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    document_ids: list[str] = Field(min_length=1, max_length=MAX_DOCUMENTS)


@router.post(
    '',
    response_model=VisitPlan,
    response_model_exclude_unset=True,
    responses={code: {'model': ApiError} for code in (401, 404, 409, 422, 502, 503, 504)},
)
def create_plan(request: CreatePlanRequest) -> VisitPlan:
    document_ids = list(dict.fromkeys(request.document_ids))
    started = time.perf_counter()

    claim = None
    call_marked = False
    stage = 'claim_request'
    try:
        # Reuse completed/staged results BEFORE reading images or paying again.
        claim = claim_plan_request(document_ids)
        plan_id, existing = claim
        if existing is not None:
            return existing
        stage = 'load_document_input'
        documents = [load_document_input(document_id) for document_id in document_ids]
        stage = 'load_saved_interpretations'
        results = [load_cached_result(document) for document in documents]
        pending = [index for index, result in enumerate(results) if result is None]
        stage = 'create_vision_client'
        client = create_client() if pending else None
        deadline = started + REQUEST_BUDGET_SECONDS
        call_lock = threading.Lock()
        def start_calls():
            nonlocal call_marked
            with call_lock:
                if not call_marked:
                    claim.start()
                    call_marked = True
        stage = 'interpret_documents'
        failures: dict[int, Exception] = {}
        if pending:
            pool = ThreadPoolExecutor(max_workers=VISION_CONCURRENCY)
            try:
                futures = {index: pool.submit(_interpret_with_budget, documents[index], client, deadline, start_calls)
                           for index in pending}
                for index, future in futures.items():
                    try:
                        results[index] = future.result(timeout=max(0, deadline - time.perf_counter()))
                    except (FutureTimeout, VisionBusy, VisionFailed) as exc:
                        failures[index] = exc
            finally:
                pool.shutdown(wait=False, cancel_futures=True)
        if failures:
            raise PartialVisionFailure(failures)
        stage = 'build_plan'
        plan = build_plan(plan_id=plan_id, results=results,
            page_counts=[len(document.pages) for document in documents],
            file_ids=[[page.file_id for page in document.pages] for document in documents],
            # 끝내 읽지 못한 페이지를 빼고 만든 결과면 화면에서 '일부 장 누락'을 알릴 수 있게 표시한다.
            completeness='missing_pages' if any(getattr(document, 'missing_pages', None) for document in documents) else 'unknown')
    except Exception as exc:
        _log_failure(stage, exc)
        if isinstance(exc, PartialVisionFailure) and claim is not None:
            return _vision_failure_response(claim, exc, document_ids, call_marked)
        if claim is not None:
            try:
                if isinstance(exc, HospitalMergeError):
                    claim.reject(exc.code)
                else:
                    claim.failed()
            except AzureError as recovery_exc:
                _log_failure('record_failure', recovery_exc)
                if isinstance(exc, HospitalMergeError):
                    try:
                        claim.failed()
                    except AzureError:
                        pass
                    raise OperationError(503, 'hospital_validation_record_failed', claim.operation_id, 'uncertain') from None
        if isinstance(exc, HospitalMergeError):
            raise OperationError(422, exc.code, claim.operation_id, 'rejected') from None
        if isinstance(exc, OperationError):
            raise
        if isinstance(exc, DocumentNotFound):
            raise HTTPException(status_code=404, detail='안내문 인식 결과를 찾을 수 없습니다.') from None
        if isinstance(exc, DocumentOcrFailed):
            # 다시 요청해도 결과가 같으므로 '아직'이 아니라 다시 촬영하도록 안내한다.
            return JSONResponse(status_code=422, content={
                'error_code': 'document_ocr_failed',
                'message': '읽지 못한 사진이 있어 일정을 만들 수 없어요. 그 사진을 다시 찍어 보내 주세요.',
                'detail': {'document_id': exc.args[0] if exc.args else None},
            })
        if isinstance(exc, DocumentNotReady):
            raise HTTPException(status_code=409, detail='안내문 인식이 아직 끝나지 않았습니다.') from None
        if isinstance(exc, FutureTimeout):
            raise HTTPException(status_code=504, detail='안내문 해석 시간이 초과되었습니다.') from None
        if isinstance(exc, VisionBusy):
            raise HTTPException(status_code=503, detail='다른 안내문을 처리 중입니다. 잠시 후 다시 보내 주세요.') from None
        if isinstance(exc, VisionFailed):
            raise HTTPException(status_code=502, detail='안내문 내용을 해석하지 못했습니다.') from None
        if isinstance(exc, (InputsNotConfigured, InputsUnavailable, PlanStoreNotConfigured,
                            VisionNotConfigured, AzureError, PlanRepositoryError)):
            raise HTTPException(status_code=503, detail='분석 서비스 또는 저장소 설정을 확인해 주세요.') from None
        raise

    staged = False
    stage = 'stage_result'
    try:
        # Checkpoint validated data before final publication, for storage-only recovery.
        claim.stage(plan.model_dump(mode='json', exclude_unset=True),
                    result_policy=HOSPITAL_MERGE_POLICY if len(document_ids) > 1 else None)
        staged = True
        stage = 'save_plan'
        save_plan(plan)
        stage = 'complete_claim'
        claim.complete()
    except Exception as exc:
        _log_failure(stage, exc)
        try:
            claim.failed()
        except AzureError as recovery_exc:
            _log_failure('record_failure', recovery_exc)
        raise OperationError(503, 'result_persistence_pending', claim.operation_id,
                             'persisting' if staged else 'uncertain', staged) from None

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
