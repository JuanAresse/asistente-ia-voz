import uuid

from httpx import AsyncClient

from tests.helpers import UNREACHABLE_DATABASE_URL, app_client


async def test_profile_is_created_lazily_on_first_contact(client: AsyncClient) -> None:
    profile_id = str(uuid.uuid4())

    response = await client.get("/api/profile", headers={"X-Vox-Profile": profile_id})

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == profile_id
    assert body["idioma_preferido"] == "es"
    assert "creado_en" in body


async def test_profile_is_stable_across_requests(client: AsyncClient) -> None:
    profile_id = str(uuid.uuid4())
    headers = {"X-Vox-Profile": profile_id}

    first = await client.get("/api/profile", headers=headers)
    second = await client.get("/api/profile", headers=headers)

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json() == first.json()


async def test_profiles_are_isolated_between_identifiers(client: AsyncClient) -> None:
    first_id = str(uuid.uuid4())
    second_id = str(uuid.uuid4())

    first = await client.get("/api/profile", headers={"X-Vox-Profile": first_id})
    second = await client.get("/api/profile", headers={"X-Vox-Profile": second_id})
    first_again = await client.get("/api/profile", headers={"X-Vox-Profile": first_id})
    second_again = await client.get("/api/profile", headers={"X-Vox-Profile": second_id})

    assert first.json()["id"] == first_again.json()["id"] == first_id
    assert second.json()["id"] == second_again.json()["id"] == second_id
    assert first.json()["id"] != second.json()["id"]


async def test_profile_header_is_required(client: AsyncClient) -> None:
    response = await client.get("/api/profile")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "perfil_requerido"


async def test_profile_header_must_be_a_uuid(client: AsyncClient) -> None:
    response = await client.get("/api/profile", headers={"X-Vox-Profile": "no-es-un-uuid"})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "perfil_invalido"


async def test_unexpected_error_uses_the_uniform_error_envelope() -> None:
    async with app_client(UNREACHABLE_DATABASE_URL, raise_app_exceptions=False) as client:
        response = await client.get("/api/profile", headers={"X-Vox-Profile": str(uuid.uuid4())})

    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "error_interno", "message": "Error interno del servidor"}
    }
