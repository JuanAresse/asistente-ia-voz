from __future__ import annotations

import re
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from opentelemetry.sdk.trace import TracerProvider

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import (
    avisos,
    conversations,
    health,
    lists,
    memories,
    notes,
    profile,
    provider,
    ws,
)
from app.config import Settings, get_settings
from app.db import create_engine, create_sessionmaker
from app.errors import ApiError
from app.logging import (
    bind_request_id,
    configure_logging,
    log_event,
    reset_request_id,
)
from app.observability.trazas import crear_trazas
from app.rate_limit import RateLimiter
from app.services.avisos import HubAvisos, PlanificadorAvisos

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Permitted-Cross-Domain-Policies": "none",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
}

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _request_id_valido(valor: str | None) -> str:
    if valor is not None and _REQUEST_ID_RE.fullmatch(valor):
        return valor
    return uuid.uuid4().hex


def error_response(
    status_code: int,
    code: str,
    message: str,
    *,
    retry_after: int | None = None,
) -> JSONResponse:
    """Único lugar donde se construye el sobre uniforme de error de la API."""
    error: dict[str, object] = {"code": code, "message": message}
    if retry_after is not None:
        error["retry_after"] = retry_after
    return JSONResponse(status_code=status_code, content={"error": error})


def create_app(
    settings: Settings | None = None, *, tracer_provider: TracerProvider | None = None
) -> FastAPI:
    resolved = settings or get_settings()
    configure_logging(resolved.log_level)
    trazas = crear_trazas(resolved, tracer_provider=tracer_provider)
    engine = create_engine(resolved.database_url)
    sessionmaker = create_sessionmaker(engine)
    hub_avisos = HubAvisos()
    planificador_avisos = PlanificadorAvisos(
        sessionmaker=sessionmaker,
        hub=hub_avisos,
        intervalo=resolved.avisos_scheduler_interval_seconds,
        timeout_seconds=resolved.provider_timeout_seconds,
    )
    rate_limiter = RateLimiter(
        window_seconds=resolved.rate_limit_window_seconds,
        max_ws_connections=resolved.rate_limit_ws_connections,
        max_turns=resolved.rate_limit_turns,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await planificador_avisos.iniciar()
        try:
            yield
        finally:
            await planificador_avisos.detener()
            trazas.apagar()
            await engine.dispose()

    app = FastAPI(title=resolved.app_name, version=resolved.app_version, lifespan=lifespan)
    app.state.settings = resolved
    app.state.trazas = trazas
    app.state.engine = engine
    app.state.sessionmaker = sessionmaker
    app.state.hub_avisos = hub_avisos
    app.state.planificador_avisos = planificador_avisos
    app.state.rate_limiter = rate_limiter

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Accept", "Content-Type", "X-Vox-Profile", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
        max_age=600,
    )

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = _request_id_valido(request.headers.get("X-Request-ID"))
        request.state.request_id = request_id
        token = bind_request_id(request_id)
        started = time.perf_counter()
        try:
            try:
                response = await call_next(request)
                response.headers.setdefault("X-Request-ID", request_id)
            except Exception as exc:
                error_code = "error_interno"
                request.state.error_code = error_code
                log_event(
                    "unhandled_error",
                    level="error",
                    request_id=request_id,
                    path=request.url.path,
                    error_type=type(exc).__name__,
                    error_code=error_code,
                )
                response = error_response(500, error_code, "Error interno del servidor")
            response.headers["X-Request-ID"] = request_id
            for header, value in SECURITY_HEADERS.items():
                response.headers.setdefault(header, value)
            log_event(
                "request",
                request_id=request_id,
                method=request.method,
                path=request.url.path,
                status=response.status_code,
                duration_ms=round((time.perf_counter() - started) * 1000, 2),
                error_code=getattr(request.state, "error_code", None),
            )
            return response
        finally:
            reset_request_id(token)

    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, exc: ApiError) -> JSONResponse:
        request.state.error_code = exc.code
        return error_response(exc.status_code, exc.code, exc.message, retry_after=exc.retry_after)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        request.state.error_code = "peticion_invalida"
        return error_response(422, "peticion_invalida", "La petición no es válida")

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        request.state.error_code = "http_error"
        return error_response(exc.status_code, "http_error", str(exc.detail))

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        request.state.error_code = "error_interno"
        return error_response(500, "error_interno", "Error interno del servidor")

    app.include_router(health.router, prefix="/api")
    app.include_router(profile.router, prefix="/api")
    app.include_router(provider.router, prefix="/api")
    app.include_router(conversations.router, prefix="/api")
    app.include_router(memories.router, prefix="/api")
    app.include_router(notes.router, prefix="/api")
    app.include_router(lists.router, prefix="/api")
    app.include_router(avisos.router, prefix="/api")
    app.include_router(ws.router)

    return app


app = create_app()
