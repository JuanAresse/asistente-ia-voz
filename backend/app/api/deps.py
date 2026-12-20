import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import ApiError


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    sessionmaker = request.app.state.sessionmaker
    async with sessionmaker() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


def require_profile_id(x_vox_profile: Annotated[str | None, Header()] = None) -> uuid.UUID:
    if x_vox_profile is None or not x_vox_profile.strip():
        raise ApiError(400, "perfil_requerido", "Falta la cabecera X-Vox-Profile")
    try:
        return uuid.UUID(x_vox_profile.strip())
    except ValueError as exc:
        raise ApiError(400, "perfil_invalido", "X-Vox-Profile debe ser un UUID válido") from exc


PerfilIdDep = Annotated[uuid.UUID, Depends(require_profile_id)]
