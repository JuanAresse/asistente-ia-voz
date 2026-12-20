import json
import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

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
from app.logging import LOGGER_NAME, configure_logging
from app.services.avisos import HubAvisos, PlanificadorAvisos

logger = logging.getLogger(LOGGER_NAME)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
}


def error_response(status_code: int, code: str, message: str) -> JSONResponse:
    """Único lugar donde se construye el sobre uniforme de error de la API."""
    return JSONResponse(
        status_code=status_code, content={"error": {"code": code, "message": message}}
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or get_settings()
    configure_logging(resolved.log_level)
    engine = create_engine(resolved.database_url)
    sessionmaker = create_sessionmaker(engine)
    hub_avisos = HubAvisos()
    planificador_avisos = PlanificadorAvisos(
        sessionmaker=sessionmaker,
        hub=hub_avisos,
        intervalo=resolved.avisos_scheduler_interval_seconds,
        timeout_seconds=resolved.provider_timeout_seconds,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await planificador_avisos.iniciar()
        try:
            yield
        finally:
            await planificador_avisos.detener()
            await engine.dispose()

    app = FastAPI(title=resolved.app_name, version=resolved.app_version, lifespan=lifespan)
    app.state.settings = resolved
    app.state.engine = engine
    app.state.sessionmaker = sessionmaker
    app.state.hub_avisos = hub_avisos
    app.state.planificador_avisos = planificador_avisos

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins_list,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        logger.info(
            json.dumps(
                {
                    "event": "request",
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                }
            )
        )
        return response

    @app.exception_handler(ApiError)
    async def handle_api_error(_: Request, exc: ApiError) -> JSONResponse:
        return error_response(exc.status_code, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(422, "peticion_invalida", "La petición no es válida")

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return error_response(exc.status_code, "http_error", str(exc.detail))

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            json.dumps(
                {
                    "event": "unhandled_error",
                    "path": request.url.path,
                    "error_type": type(exc).__name__,
                }
            )
        )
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
