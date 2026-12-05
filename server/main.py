import logging
import os
import secrets

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .routers.plans import router as plans_router
from .routers.documents import router as documents_router
from .routers.operations import router as operations_router
from .routers.speech import router as speech_router
from .routers.plain import router as plain_router
from .routers.layout import router as layout_router
from .services.operations import OperationError
from .services.plan_builder import HospitalMergeError
from .services.device_access import current_device_hash


logger = logging.getLogger(__name__)
ERROR_CODES = {
    400: 'invalid_request', 401: 'unauthorized', 404: 'not_found',
    409: 'not_ready', 413: 'payload_too_large', 415: 'unsupported_media_type',
    500: 'internal_error', 502: 'upstream_failed', 503: 'service_unavailable',
    504: 'upstream_timeout',
}
# 작업 상태 오류마다 사용자에게 보여 줄 안내. 목록에 없는 코드는 기본 안내를 쓴다.
OPERATION_MESSAGES = {
    'operation_not_found': '요청 기록을 찾을 수 없어요. 안내문을 다시 등록해 주세요.',
    'analysis_in_progress': '이 안내문은 아직 처리 중이에요. 잠시 후 다시 확인해 주세요.',
    'operation_contended': '같은 요청이 동시에 처리되고 있어요. 잠시 후 다시 확인해 주세요.',
    'operation_lease_expired': '처리가 지연되고 있어요. 잠시 후 다시 확인해 주세요.',
    'analysis_expired': '결과 보관 기간이 지나 볼 수 없어요. 안내문을 다시 등록해 주세요.',
    'analysis_result_missing': '저장된 결과를 찾을 수 없어요. 안내문을 다시 등록해 주세요.',
}
DEFAULT_OPERATION_MESSAGE = '처리 상태를 확인해 주세요. 결과 불명 또는 만료된 요청은 자동으로 재분석하지 않습니다.'


def create_app() -> FastAPI:
    application = FastAPI(title='병원채비 API')
    api_key = os.environ.get('API_KEY', '')

    def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
        if not api_key:
            raise HTTPException(status_code=500, detail='서버 인증 설정이 필요합니다.')
        if x_api_key is None or not secrets.compare_digest(
            x_api_key.encode('utf-8'), api_key.encode('utf-8')
        ):
            raise HTTPException(status_code=401, detail='API 키를 확인해 주세요.')

    @application.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                'error_code': ERROR_CODES.get(exc.status_code, f'http_{exc.status_code}'),
                'message': str(exc.detail),
                'detail': None,
            },
            headers=exc.headers,
        )

    @application.exception_handler(OperationError)
    async def operation_error(_request: Request, exc: OperationError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={
            'error_code': exc.code,
            'message': HospitalMergeError.MESSAGES.get(exc.code)
                or OPERATION_MESSAGES.get(exc.code, DEFAULT_OPERATION_MESSAGE),
            'detail': {'operation_id': exc.operation_id, 'state': exc.state, 'retryable': exc.retryable,
                       **({'retry_after_seconds': exc.retry_after_seconds} if exc.retry_after_seconds else {})},
        }, headers={'Retry-After': str(exc.retry_after_seconds)} if exc.retry_after_seconds else None)

    @application.exception_handler(Exception)
    async def internal_error(_request: Request, exc: Exception) -> JSONResponse:
        # 키, 문서 원문, 검증 오류의 입력값을 로그나 응답에 담지 않는다.
        logger.error('Unhandled server error: %s', type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={
                'error_code': 'internal_error',
                'message': '서버에서 요청을 처리하지 못했습니다.',
                'detail': None,
            },
        )

    @application.get('/health')
    def health() -> dict[str, str]:
        return {'status': 'ok'}

    dependencies = [Depends(require_api_key), Depends(current_device_hash)]
    application.include_router(plans_router, dependencies=dependencies)
    application.include_router(documents_router, dependencies=dependencies)
    application.include_router(operations_router, dependencies=dependencies)
    application.include_router(speech_router, dependencies=dependencies)
    application.include_router(plain_router, dependencies=dependencies)
    application.include_router(layout_router, dependencies=dependencies)

    origins = [origin.strip() for origin in os.environ.get('CORS_ORIGINS', '').split(',') if origin.strip()]
    if origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=['GET', 'POST'],
            allow_headers=['X-API-Key', 'Content-Type', 'X-Device-Token'],
        )
    return application


app = create_app()
