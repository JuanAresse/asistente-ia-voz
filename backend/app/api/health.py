from fastapi import APIRouter, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.errors import ApiError
from app.logging import log_event

router = APIRouter(tags=["salud"])


@router.get("/health")
async def health(request: Request) -> dict[str, str]:
    settings = request.app.state.settings
    return {"status": "ok", "version": settings.app_version}


@router.get("/ready")
async def ready(request: Request) -> dict[str, str]:
    engine: AsyncEngine = request.app.state.engine
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception as exc:
        log_event(
            "ready_failed",
            level="warning",
            error_type=type(exc).__name__,
            error_code="base_de_datos_no_disponible",
        )
        raise ApiError(503, "base_de_datos_no_disponible", "La base de datos no responde") from exc
    return {"status": "ready"}
