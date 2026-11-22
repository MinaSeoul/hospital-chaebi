import logging
import os
import secrets

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .routers.documents import router as documents_router
from .routers.plans import router as plans_router
from .routers.speech import router as speech_router


logger = logging.getLogger(__name__)
ERROR_CODES = {
    400: 'invalid_request',
    401: 'unauthorized',
    404: 'not_found',
    413: 'payload_too_large',
    415: 'unsupported_media_type',
    500: 'internal_error',
    503: 'service_unavailable',
}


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

    @application.exception_handler(Exception)
    async def internal_error(_request: Request, exc: Exception) -> JSONResponse:
        # 예외 메시지에 원문이나 인증정보가 포함될 수 있다.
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

    application.include_router(plans_router, dependencies=[Depends(require_api_key)])
    application.include_router(documents_router, dependencies=[Depends(require_api_key)])
    application.include_router(speech_router, dependencies=[Depends(require_api_key)])

    origins = [origin.strip() for origin in os.environ.get('CORS_ORIGINS', '').split(',') if origin.strip()]
    if origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=['GET', 'POST'],
            allow_headers=['X-API-Key'],
        )
    return application


app = create_app()
