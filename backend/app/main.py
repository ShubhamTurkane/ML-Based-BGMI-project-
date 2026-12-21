import logging
import math
import threading
import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.types import ASGIApp

from app.api.routes import analyze, health, report
from app.config import APP_VERSION, get_settings
from app.core.ocr import warmup_ocr
from app.schemas.analysis import AppError, ErrorDetail, ErrorResponse

logger = logging.getLogger("cheatcheck.api")

RATE_LIMITED_PATHS = frozenset({"/api/analyze", "/api/review", "/api/report"})
RATE_LIMIT_WINDOW_SECONDS = 60.0
RATE_LIMIT_PRUNE_INTERVAL_SECONDS = 60.0


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float, prune_interval_seconds: float) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self.prune_interval_seconds = prune_interval_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._last_prune = time.monotonic()

    def check(self, key: str) -> tuple[bool, int]:
        if self.limit <= 0:
            return True, 0
        now = time.monotonic()
        with self._lock:
            self._prune_if_due(now)
            hits = self._hits[key]
            cutoff = now - self.window_seconds
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= self.limit:
                retry_after = max(1, math.ceil(hits[0] + self.window_seconds - now))
                return False, retry_after
            hits.append(now)
            return True, 0

    def _prune_if_due(self, now: float) -> None:
        if now - self._last_prune < self.prune_interval_seconds:
            return
        self._last_prune = now
        cutoff = now - self.window_seconds
        for key in list(self._hits):
            hits = self._hits[key]
            if not hits or hits[-1] <= cutoff:
                del self._hits[key]


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded is not None:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    client = request.client
    if client is not None and client.host:
        return client.host
    return "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, limiter: RateLimiter) -> None:
        super().__init__(app)
        self._limiter = limiter

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method == "POST" and request.url.path in RATE_LIMITED_PATHS:
            allowed, retry_after = self._limiter.check(get_client_ip(request))
            if not allowed:
                error = AppError(
                    code="rate_limited",
                    message=f"Rate limit exceeded. Try again in {retry_after} seconds.",
                    status_code=429,
                    headers={"Retry-After": str(retry_after)},
                )
                return error_response(error)
        return await call_next(request)


def error_response(error: AppError) -> JSONResponse:
    detail = ErrorDetail(
        code=error.code, message=error.message, missing_fields=error.missing_fields,
        partial_stats=error.partial_stats, ratio_label=error.ratio_label,
    )
    body = ErrorResponse(detail=detail)
    return JSONResponse(
        status_code=error.status_code,
        content=jsonable_encoder(body, exclude_none=True),
        headers=error.headers,
    )


def field_name(loc: object) -> str:
    parts: list[str] = []
    if isinstance(loc, (list, tuple)):
        for item in loc:
            text = str(item)
            if not parts and text in {"body", "query", "path"}:
                continue
            parts.append(text)
    return ".".join(parts)


def missing_fields(errors: list[dict[str, object]]) -> list[str]:
    missing: list[str] = []
    for error in errors:
        if error.get("type") != "missing":
            continue
        field = field_name(error.get("loc"))
        if field and field not in missing:
            missing.append(field)
    return missing


def validation_message(errors: list[dict[str, object]]) -> str:
    parts: list[str] = []
    for error in errors:
        field = field_name(error.get("loc"))
        message = str(error.get("msg", "Invalid value"))
        parts.append(f"{field}: {message}" if field else message)
    if not parts:
        return "Invalid request."
    return "Invalid request. " + "; ".join(parts)


async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return error_response(exc)


async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = exc.errors()
    detail = ErrorDetail(
        code="invalid_request",
        message=validation_message(errors),
        missing_fields=missing_fields(errors) or None,
    )
    body = ErrorResponse(detail=detail)
    return JSONResponse(status_code=422, content=jsonable_encoder(body, exclude_none=True))


async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error while processing %s %s", request.method, request.url.path)
    detail = ErrorDetail(code="internal_error", message="An unexpected error occurred.")
    body = ErrorResponse(detail=detail)
    return JSONResponse(status_code=500, content=jsonable_encoder(body, exclude_none=True))


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    if settings.warmup_ocr:
        warmup_thread = threading.Thread(target=warmup_ocr, name="ocr-warmup", daemon=True)
        warmup_thread.start()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="CheatCheck BGMI API",
        description="Indicative AI analysis of BGMI player stat screenshots.",
        version=APP_VERSION,
        lifespan=lifespan,
    )
    limiter = RateLimiter(
        limit=settings.rate_limit_per_minute,
        window_seconds=RATE_LIMIT_WINDOW_SECONDS,
        prune_interval_seconds=RATE_LIMIT_PRUNE_INTERVAL_SECONDS,
    )
    application.add_middleware(RateLimitMiddleware, limiter=limiter)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.cors_origin_regex or None,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )
    application.add_exception_handler(AppError, handle_app_error)
    application.add_exception_handler(RequestValidationError, handle_validation_error)
    application.add_exception_handler(Exception, handle_unexpected_error)
    application.include_router(health.router, prefix="/api")
    application.include_router(analyze.router, prefix="/api")
    application.include_router(report.router, prefix="/api")
    return application


app = create_app()
