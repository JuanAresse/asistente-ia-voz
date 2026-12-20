from fastapi import APIRouter
from sqlalchemy.dialects.postgresql import insert

from app.api.deps import PerfilIdDep, SessionDep
from app.models import Perfil
from app.schemas import PerfilOut

router = APIRouter(tags=["perfil"])


@router.get("/profile", response_model=PerfilOut)
async def get_or_create_profile(perfil_id: PerfilIdDep, session: SessionDep) -> Perfil:
    perfil = await session.get(Perfil, perfil_id)
    if perfil is None:
        statement = (
            insert(Perfil).values(id=perfil_id).on_conflict_do_nothing(index_elements=[Perfil.id])
        )
        await session.execute(statement)
        await session.commit()
        perfil = await session.get(Perfil, perfil_id)
    if perfil is None:
        raise RuntimeError("No se pudo crear el Perfil")
    return perfil
