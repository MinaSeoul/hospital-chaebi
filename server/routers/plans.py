import logging
import json
import os
import time
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from azure.core.exceptions import AzureError

from ..schemas.visit_plan import ApiError, VisitPlan
from ..schemas.preparation_links import LinkRequest, LinkResponse
from ..services.preparation_matching import cached_match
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
from ..services.device_access import current_device_hash, check_document_access, check_plan_access
from ..services.blob import BlobNotConfigured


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
    """일부(또는 전부) 문서의 해석이 실패했거나 아직 끝나지 않았다."""
    def __init__(self, failures: dict[int, Exception], in_flight: dict, unsaved: dict):
        super().__init__('vision failed for some documents')
        self.failures = failures    # 끝난 실패
        self.in_flight = in_flight  # 시간 안에 끝나지 않아 아직 돌고 있는 호출 (index → future)
        self.unsaved = unsaved      # 해석은 성공했지만 저장에 실패한 결과 (index → VisionResult)


def _vision_code(exc: Exception) -> str:
    """failed_documents[].code. 요청 시간 초과와 실제 해석 실패를 구분한다.

    - vision_running: 요청 시간 안에 끝나지 않았고 호출은 아직 진행 중 (실패 아님, 끝나면 저장됨)
    - vision_not_started: 요청 시간이 다 돼 호출하지 않음 / vision_busy: 동시 호출 한도로 호출하지 않음
    - vision_timeout: Azure OpenAI 호출 자체가 시간 초과로 끝남 (일시적 실패)
    - vision_unavailable: 연결 오류·429·5xx (일시적 실패)
    - vision_unreadable: 응답 형식 오류·잘린 응답·입력 없음 (다시 해도 같은 실패)
    """
    if isinstance(exc, FutureTimeout):
        return 'vision_not_started'
    if isinstance(exc, VisionBusy):
        return 'vision_busy'
    if isinstance(exc, VisionFailed) and getattr(exc, 'retryable', False):
        return 'vision_timeout' if str(exc) == 'timeout' else 'vision_unavailable'
    return 'vision_unreadable'


def _is_final(exc: Exception) -> bool:
    """다시 불러도 같은 결과가 나올 실패(응답 형식 오류·잘린 응답·입력 없음)."""
    return isinstance(exc, VisionFailed) and not getattr(exc, 'retryable', False)


def _resave(documents, unsaved: dict) -> bool:
    """해석은 성공했는데 저장하지 못한 결과를 한 번 더 저장한다. 하나라도 못 하면 False."""
    return all([save_cached_result(documents[index], result) for index, result in unsaved.items()])


def _retry_delay(failures: dict) -> int:
    return max((getattr(exc, 'retry_after_seconds', 0) for exc in failures.values()), default=0)


def _close_attempt(claim, failures: dict, saved: bool, called: bool) -> tuple[str, bool]:
    """이번 시도를 마무리하고 (state, retryable)을 돌려준다.

    - 저장하지 못한 해석이 있으면 다시 열지 않는다 (다시 열면 같은 문서에 또 비용이 든다)
    - 다시 해도 같을 실패가 있으면 다시 열지 않는다
    - 일시적 실패만 있으면 첫 시도 포함 MAX_VISION_ATTEMPTS번까지 다시 열고, 성공만 남았으면 항상 연다
    """
    try:
        if saved and not any(_is_final(exc) for exc in failures.values()):
            if called and (not failures or claim.failed_attempts() + 1 < MAX_VISION_ATTEMPTS):
                code = _vision_code(next(iter(failures.values()))) if failures else 'vision_running'
                delay = _retry_delay(failures)
                if delay:
                    claim.release_for_retry(code, retry_after_seconds=delay)
                    return 'preparing', False
                claim.release_for_retry(code)
                return 'retryable', True
            if not called:
                claim.failed()  # 호출 전 실패: 비용이 없으므로 다시 시도 가능
                return 'retryable', True
        claim.failed()  # 호출 후 실패를 다시 열 수 없으면 결과 불명으로 막는다
        return ('uncertain', False) if called else ('retryable', True)
    except AzureError as recovery_exc:
        _log_failure('record_failure', recovery_exc)
        return 'uncertain', False


def _finish_in_background(claim, failure: PartialVisionFailure, documents) -> None:
    """시간 안에 끝나지 않은 호출이 끝난 뒤에 해석을 저장하고 다시 시도를 연다.

    그 전까지 요청 기록은 'calling'으로 남아 같은 묶음을 다시 보내도 409(처리 중)가 되어,
    아직 돌고 있는 문서를 Vision에 또 보내지 않는다.
    """
    lock = threading.Lock()
    remaining = set(failure.in_flight)
    failures = dict(failure.failures)
    unsaved = dict(failure.unsaved)

    def finished(index, future):
        try:
            if future.cancelled():
                failures[index] = VisionBusy()  # 시작 전에 취소됨: 호출하지 않음
            elif future.exception() is not None:
                failures[index] = future.exception()
            elif not save_cached_result(documents[index], future.result()):
                unsaved[index] = future.result()
        except Exception as exc:  # 마무리 중 예외도 실패로 기록하고 끝까지 정리한다
            failures[index] = exc
        with lock:
            remaining.discard(index)
            last = not remaining
        if last:
            state, _ = _close_attempt(claim, failures, _resave(documents, unsaved), called=True)
            logger.info('Plan background interpretation finished operation=%s state=%s failed=%d',
                        claim.operation_id, state, len(failures))

    for index, future in failure.in_flight.items():
        future.add_done_callback(lambda done, index=index: finished(index, done))


def _vision_failure_response(claim, failure: PartialVisionFailure, documents, document_ids, called: bool) -> JSONResponse:
    failed = [{'position': index + 1, 'document_id': document_ids[index],
               'code': 'vision_running' if index in failure.in_flight else _vision_code(failure.failures[index])}
              for index in sorted({*failure.failures, *failure.in_flight})]
    if failure.in_flight:
        _finish_in_background(claim, failure, documents)
        return JSONResponse(status_code=504, content={
            'error_code': 'upstream_timeout',
            'message': '안내문을 아직 해석하고 있어요. 잠시 뒤 처리 상태를 확인해 주세요.',
            'detail': {'operation_id': claim.operation_id, 'state': 'calling', 'retryable': False,
                       'failed_documents': failed},
        })
    state, retryable = _close_attempt(claim, failure.failures, _resave(documents, failure.unsaved), called)
    delay = _retry_delay(failure.failures) if state == 'preparing' else 0
    codes = {item['code'] for item in failed}
    if codes & {'vision_timeout', 'vision_not_started'}:
        status, code, message = 504, 'upstream_timeout', '안내문 해석 시간이 초과되었습니다.'
    elif codes == {'vision_busy'}:
        status, code, message = 503, 'service_unavailable', '다른 안내문을 처리 중입니다. 잠시 후 다시 보내 주세요.'
    else:
        status, code, message = 502, 'upstream_failed', '안내문 내용을 해석하지 못했습니다.'
    if delay:
        status, code, message = 503, 'service_unavailable', '요청이 몰려 잠시 기다리고 있어요. 잠시 뒤 처리 상태를 확인해 주세요.'
    if not retryable and any(_is_final(exc) for exc in failure.failures.values()):
        message += ' 사진을 다시 찍어 보내 주세요.'
    elif retryable and len(failed) < len(document_ids):
        message += ' 해석한 안내문은 저장해 두었어요. 다시 보내면 나머지만 해석해요.'
    return JSONResponse(status_code=status, content={
        'error_code': code, 'message': message,
        'detail': {'operation_id': claim.operation_id, 'state': state, 'retryable': retryable,
                   'failed_documents': failed, **({'retry_after_seconds': delay} if delay else {})},
    }, headers={'Retry-After': str(delay)} if delay else None)


def _interpret_with_budget(document, client, deadline, start_calls):
    remaining = deadline - time.perf_counter()
    if remaining <= 0:
        raise FutureTimeout
    if not _vision_slots.acquire(blocking=False):
        raise VisionBusy
    try:
        bounded_client = client.with_options(timeout=remaining, max_retries=0)
        start_calls()
        return interpret_document(document, bounded_client)
    finally:
        _vision_slots.release()


class CreatePlanRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    document_ids: list[str] = Field(min_length=1, max_length=MAX_DOCUMENTS)


@router.post(
    '',
    response_model=VisitPlan,
    response_model_exclude_unset=True,
    responses={code: {'model': ApiError} for code in (401, 404, 409, 422, 502, 503, 504)},
)
def create_plan(request: CreatePlanRequest, device_hash: str | None = Depends(current_device_hash)) -> VisitPlan:
    document_ids = list(dict.fromkeys(request.document_ids))
    started = time.perf_counter()

    claim = None
    call_marked = False
    stage = 'claim_request'
    try:
        # Reuse completed/staged results BEFORE reading images or paying again.
        # Check every input before acquiring, returning cached output or calling AI.
        for document_id in document_ids:
            check_document_access(document_id, device_hash, require_owned=True)
        claim = claim_plan_request(document_ids, device_hash)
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
        in_flight: dict = {}
        unsaved: dict = {}
        if pending:
            pool = ThreadPoolExecutor(max_workers=VISION_CONCURRENCY)
            try:
                futures = {index: pool.submit(_interpret_with_budget, documents[index], client, deadline, start_calls)
                           for index in pending}
                for index, future in futures.items():
                    try:
                        results[index] = future.result(timeout=max(0, deadline - time.perf_counter()))
                    except FutureTimeout as exc:
                        if future.done():
                            failures[index] = exc  # 시간 예산이 다 돼 호출하지 않고 멈춤
                        else:
                            in_flight[index] = future  # 호출이 아직 돌고 있음: 끝날 때까지 다시 열지 않는다
                    except (VisionBusy, VisionFailed) as exc:
                        failures[index] = exc
                    else:
                        # 다른 문서가 실패해도 이 문서는 다시 해석하지 않도록 바로 저장한다.
                        if not save_cached_result(documents[index], results[index]):
                            unsaved[index] = results[index]
            finally:
                pool.shutdown(wait=False, cancel_futures=True)
        if failures or in_flight:
            raise PartialVisionFailure(failures, in_flight, unsaved)
        stage = 'build_plan'
        plan = build_plan(plan_id=plan_id, results=results,
            page_counts=[len(document.pages) for document in documents],
            file_ids=[[page.file_id for page in document.pages] for document in documents],
            # 끝내 읽지 못한 페이지를 빼고 만든 결과면 화면에서 '일부 장 누락'을 알릴 수 있게 표시한다.
            completeness='missing_pages' if any(getattr(document, 'missing_pages', None) for document in documents) else 'unknown')
    except Exception as exc:
        _log_failure(stage, exc)
        if isinstance(exc, PartialVisionFailure) and claim is not None:
            return _vision_failure_response(claim, exc, documents, document_ids, call_marked)
        if claim is not None:
            try:
                if isinstance(exc, HospitalMergeError):
                    logger.warning('Hospital merge rejected operation=%s code=%s cached_positions=%s diagnostics=%s',
                                   claim.operation_id, exc.code,
                                   [index + 1 for index in range(len(results)) if index not in pending],
                                   json.dumps(exc.checks, sort_keys=True))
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
            raise HTTPException(status_code=404, detail='결과를 찾을 수 없습니다.') from None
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
        if isinstance(exc, (BlobNotConfigured, InputsNotConfigured, InputsUnavailable, PlanStoreNotConfigured,
                            VisionNotConfigured, AzureError, PlanRepositoryError)):
            raise HTTPException(status_code=503, detail='분석 서비스 또는 저장소 설정을 확인해 주세요.') from None
        raise

    staged = False
    stage = 'stage_result'
    try:
        from ..services.retention import for_plan
        from ..services.operations import now
        retention = for_plan(plan, now())
        if retention is not None:
            plan = plan.model_copy(update={'retention': retention})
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
def read_plan(plan_id: str, device_hash: str | None = Depends(current_device_hash)) -> VisitPlan:
    try:
        check_plan_access(plan_id, device_hash)
        return get_plan(plan_id)
    except (AzureError, PlanStoreNotConfigured):
        raise HTTPException(status_code=503, detail='결과 저장소에 연결하지 못했습니다.') from None
    except PlanNotFoundError:
        raise HTTPException(status_code=404, detail='결과를 찾을 수 없습니다.') from None
    except PlanRepositoryError:
        raise HTTPException(status_code=500, detail='결과를 불러오지 못했습니다.') from None


@router.post('/{plan_id}/links', response_model=LinkResponse)
def link_preparations_to_schedules(plan_id: str, request: LinkRequest,
                                  device_hash: str | None = Depends(current_device_hash)) -> LinkResponse:
    plan = read_plan(plan_id, device_hash)
    try:
        return cached_match(plan, request)
    except Exception as exc:
        logger.warning('Preparation matching failed error=%s', type(exc).__name__)
        raise HTTPException(status_code=503, detail='일정 연결을 비교하지 못했습니다. 직접 연결할 수 있습니다.') from None
