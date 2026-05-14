import asyncio
import logging
import secrets
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.bootstrap.api_router import api_router
from app.shared.config import settings
from app.shared.observability import init_sentry, setup_logging
from app.shared.storage import storage_service

setup_logging()
logger = logging.getLogger(__name__)


_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}

_CSRF_SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}
_CSRF_EXEMPT_PATHS = {
    f"{settings.API_V1_PREFIX}/auth/login",
    f"{settings.API_V1_PREFIX}/auth/register",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """注入通用安全响应头，包括 production 下的 HSTS。"""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        for header, value in _SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        if settings.ENVIRONMENT == "production":
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=63072000; includeSubDomains; preload",
            )
        return response


class CsrfProtectionMiddleware(BaseHTTPMiddleware):
    """Cookie 登录态的双重 Cookie CSRF 防护。"""

    async def dispatch(self, request: Request, call_next):
        if self._requires_csrf_check(request):
            cookie_token = request.cookies.get(settings.CSRF_COOKIE_NAME)
            header_token = request.headers.get(settings.CSRF_HEADER_NAME)
            if not cookie_token or not header_token or not secrets.compare_digest(
                cookie_token, header_token
            ):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "请求安全校验失败，请刷新页面后重试"},
                )

        response = await call_next(request)
        self._ensure_csrf_cookie(request, response)
        return response

    @staticmethod
    def _requires_csrf_check(request: Request) -> bool:
        if request.method.upper() in _CSRF_SAFE_METHODS:
            return False
        if request.url.path in _CSRF_EXEMPT_PATHS:
            return False
        # 只保护浏览器会自动携带的 Cookie 登录态；纯 Authorization Bearer
        # 调用不受 CSRF 影响，因为跨站表单无法伪造 Authorization header。
        return bool(request.cookies.get(settings.AUTH_COOKIE_NAME)) and not request.headers.get(
            "authorization"
        )

    @staticmethod
    def _ensure_csrf_cookie(request: Request, response: Response) -> None:
        if request.cookies.get(settings.CSRF_COOKIE_NAME):
            return
        response.set_cookie(
            key=settings.CSRF_COOKIE_NAME,
            value=secrets.token_urlsafe(32),
            max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            httponly=False,
            secure=settings.AUTH_COOKIE_SECURE,
            samesite=settings.AUTH_COOKIE_SAMESITE,
            domain=settings.AUTH_COOKIE_DOMAIN,
            path="/",
        )


def _is_allowed_cors_origin(origin: str) -> bool:
    if not origin:
        return False
    return origin in settings.CORS_ORIGINS


def _apply_error_cors_headers(response: Response, request: Request) -> Response:
    origin = request.headers.get("origin")
    if not origin or not _is_allowed_cors_origin(origin):
        return response

    response.headers["Access-Control-Allow-Origin"] = origin
    response.headers["Access-Control-Allow-Credentials"] = "true"
    current_vary = response.headers.get("Vary")
    if current_vary:
        if "Origin" not in {part.strip() for part in current_vary.split(",")}:
            response.headers["Vary"] = f"{current_vary}, Origin"
    else:
        response.headers["Vary"] = "Origin"
    return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await asyncio.wait_for(asyncio.to_thread(storage_service.ensure_bucket), timeout=2)
    except Exception:
        logger.warning("storage_bucket_init_failed", exc_info=True)
    yield


def _resolve_openapi_url() -> str | None:
    if settings.ENVIRONMENT == "production" and not settings.EXPOSE_OPENAPI_IN_PRODUCTION:
        return None
    return f"{settings.API_V1_PREFIX}/openapi.json"


def _resolve_cors_origins() -> list[str]:
    """生产环境永远不允许 ``*``，开发环境保留默认值。"""
    sanitized = [origin for origin in settings.CORS_ORIGINS if origin and origin != "*"]
    return sanitized


def create_app() -> FastAPI:
    openapi_url = _resolve_openapi_url()
    app = FastAPI(
        title=settings.PROJECT_NAME,
        openapi_url=openapi_url,
        docs_url="/docs" if openapi_url else None,
        redoc_url="/redoc" if openapi_url else None,
        lifespan=lifespan,
    )
    init_sentry(app)

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(CsrfProtectionMiddleware)

    cors_origins = _resolve_cors_origins()
    if cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=[
                "Authorization",
                "Content-Type",
                "Idempotency-Key",
                "X-Requested-With",
                settings.CSRF_HEADER_NAME,
            ],
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "unhandled_request_exception method=%s path=%s",
            request.method,
            request.url.path,
            exc_info=exc,
        )
        response = JSONResponse(
            status_code=500,
            content={"detail": "服务器内部错误，请稍后重试"},
        )
        return _apply_error_cors_headers(response, request)

    app.include_router(api_router, prefix=settings.API_V1_PREFIX)

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
