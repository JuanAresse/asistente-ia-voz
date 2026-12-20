from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app

UNREACHABLE_DATABASE_URL = "postgresql+asyncpg://vox:vox@127.0.0.1:1/vox"


@asynccontextmanager
async def app_client(
    database_url: str, *, raise_app_exceptions: bool = True
) -> AsyncIterator[AsyncClient]:
    """Cliente HTTP contra una app real con la URL de base de datos indicada."""
    application = create_app(Settings(database_url=database_url))
    try:
        transport = ASGITransport(app=application, raise_app_exceptions=raise_app_exceptions)
        async with AsyncClient(transport=transport, base_url="http://test") as http_client:
            yield http_client
    finally:
        await application.state.engine.dispose()
