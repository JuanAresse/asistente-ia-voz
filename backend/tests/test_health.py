from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app

UNREACHABLE_DATABASE_URL = "postgresql+asyncpg://vox:vox@127.0.0.1:1/vox"


async def test_ready_reports_ready_when_the_database_responds(client: AsyncClient) -> None:
    response = await client.get("/api/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


async def test_ready_reports_unavailable_when_the_database_does_not_respond() -> None:
    app = create_app(Settings(database_url=UNREACHABLE_DATABASE_URL))
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/ready")
        assert response.status_code == 503
        body = response.json()
        assert body["status"] == "not_ready"
        assert body["error"]["code"] == "base_de_datos_no_disponible"
    finally:
        await app.state.engine.dispose()


async def test_health_reports_ok_without_touching_the_database() -> None:
    app = create_app(Settings(database_url=UNREACHABLE_DATABASE_URL))
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "version": "0.1.0"}
    finally:
        await app.state.engine.dispose()
