import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

logger = logging.getLogger("vox")

router = APIRouter(tags=["salud"])


@router.get("/health")
async def health(request: Request) -> dict[str, str]:
    settings = request.app.state.settings
    return {"status": "ok", "version": settings.app_version}


@router.get("/ready")
async def ready(request: Request) -> JSONResponse:
    engine: AsyncEngine = request.app.state.engine
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception:
        logger.warning("database is not ready", exc_info=True)
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "error": {
                    "code": "base_de_datos_no_disponible",
                    "message": "La base de datos no responde",
                },
            },
        )
    return JSONResponse(status_code=200, content={"status": "ready"})
