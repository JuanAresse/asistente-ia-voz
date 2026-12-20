import os
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+asyncpg://vox:vox@localhost:5433/vox")
UNREACHABLE_DATABASE_URL = "postgresql+asyncpg://vox:vox@127.0.0.1:1/vox"


@pytest.fixture
def settings() -> Settings:
    return Settings(database_url=DATABASE_URL, cors_origins="http://localhost:5173")


@pytest_asyncio.fixture
async def app(settings: Settings) -> AsyncIterator[FastAPI]:
    application = create_app(settings)
    yield application
    await application.state.engine.dispose()


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
