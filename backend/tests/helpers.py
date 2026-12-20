import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+asyncpg://vox:vox@localhost:5433/vox")
UNREACHABLE_DATABASE_URL = "postgresql+asyncpg://vox:vox@127.0.0.1:1/vox"


@asynccontextmanager
async def app_client(
    database_url: str, *, raise_app_exceptions: bool = True, **settings_overrides: Any
) -> AsyncIterator[AsyncClient]:
    """Cliente HTTP contra una app real con la configuración indicada."""
    opciones: dict[str, Any] = {"database_url": database_url, "openai_api_key": None}
    opciones.update(settings_overrides)
    application = create_app(Settings(**opciones))
    try:
        transport = ASGITransport(app=application, raise_app_exceptions=raise_app_exceptions)
        async with AsyncClient(transport=transport, base_url="http://test") as http_client:
            yield http_client
    finally:
        await application.state.engine.dispose()
