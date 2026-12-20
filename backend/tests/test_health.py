from httpx import AsyncClient

from tests.helpers import UNREACHABLE_DATABASE_URL, app_client


async def test_ready_reports_ready_when_the_database_responds(client: AsyncClient) -> None:
    response = await client.get("/api/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


async def test_ready_reports_unavailable_when_the_database_does_not_respond() -> None:
    async with app_client(UNREACHABLE_DATABASE_URL) as client:
        response = await client.get("/api/ready")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "base_de_datos_no_disponible"


async def test_health_reports_ok_without_touching_the_database() -> None:
    async with app_client(UNREACHABLE_DATABASE_URL) as client:
        response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "0.1.0"}


async def test_responses_include_security_headers_and_request_id(client: AsyncClient) -> None:
    response = await client.get("/api/health")

    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "microphone=(self)" in response.headers["permissions-policy"]
    assert response.headers["x-request-id"]
