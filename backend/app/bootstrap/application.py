import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.bootstrap.api_router import api_router
from app.shared.config import settings
from app.shared.observability import init_sentry, setup_logging
from app.shared.storage import storage_service

setup_logging()
logger = logging.getLogger(__name__)


def _apply_error_cors_headers(response: JSONResponse, request: Request) -> JSONResponse:
    origin = request.headers.get("origin")
    if not origin:
        return response
    if "*" not in settings.CORS_ORIGINS and origin not in settings.CORS_ORIGINS:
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


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.PROJECT_NAME,
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        lifespan=lifespan,
    )
    init_sentry(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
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
        return {"status": "ok", "environment": settings.ENVIRONMENT}

    return app


app = create_app()
