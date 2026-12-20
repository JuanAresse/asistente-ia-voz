"""Servicio de Notas y Listas: persistencia por Perfil y reglas de unicidad."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.notas_listas import (
    ElementoNoEncontrado,
    ListaDuplicada,
    ListaNoEncontrada,
    NotaNoEncontrada,
    limpiar_texto,
    normalizar_nombre_lista,
    normalizar_texto,
    texto_coincide,
)
from app.models import ElementoLista, Lista, Nota


def _texto_obligatorio(texto: str, mensaje: str) -> str:
    limpio = limpiar_texto(texto)
    if not limpio:
        raise ValueError(mensaje)
    return limpio


async def crear_nota(session: AsyncSession, perfil_id: uuid.UUID, contenido: str) -> Nota:
    limpio = _texto_obligatorio(contenido, "La Nota no puede estar vacía")
    ahora = datetime.now(UTC)
    nota = Nota(
        id=uuid.uuid4(),
        perfil_id=perfil_id,
        contenido=limpio,
        creado_en=ahora,
        actualizado_en=ahora,
    )
    session.add(nota)
    await session.commit()
    return nota


async def listar_notas(session: AsyncSession, perfil_id: uuid.UUID) -> list[Nota]:
    resultado = await session.execute(
        select(Nota)
        .where(Nota.perfil_id == perfil_id)
        .order_by(Nota.actualizado_en.desc(), Nota.creado_en.desc(), Nota.id.asc())
    )
    return list(resultado.scalars().all())


async def buscar_notas(session: AsyncSession, perfil_id: uuid.UUID, consulta: str) -> list[Nota]:
    limpia = limpiar_texto(consulta)
    if not limpia:
        return []
    notas = await listar_notas(session, perfil_id)
    return [nota for nota in notas if texto_coincide(nota.contenido, limpia)]


async def obtener_nota(session: AsyncSession, nota_id: uuid.UUID, perfil_id: uuid.UUID) -> Nota:
    nota = await session.get(Nota, nota_id)
    if nota is None or nota.perfil_id != perfil_id:
        raise NotaNoEncontrada
    return nota


async def actualizar_nota(session: AsyncSession, nota: Nota, contenido: str) -> Nota:
    nota.contenido = _texto_obligatorio(contenido, "La Nota no puede estar vacía")
    nota.actualizado_en = datetime.now(UTC)
    await session.commit()
    return nota


async def borrar_nota(session: AsyncSession, nota: Nota) -> None:
    await session.delete(nota)
    await session.commit()


async def borrar_nota_por_referencia(
    session: AsyncSession,
    perfil_id: uuid.UUID,
    *,
    nota_id: uuid.UUID | None = None,
    texto: str | None = None,
) -> Nota:
    if nota_id is not None:
        nota = await obtener_nota(session, nota_id, perfil_id)
        await borrar_nota(session, nota)
        return nota
    limpio = limpiar_texto(texto or "")
    if not limpio:
        raise NotaNoEncontrada
    notas = await listar_notas(session, perfil_id)
    normalizado = normalizar_texto(limpio)
    objetivo = next(
        (nota for nota in notas if normalizar_texto(nota.contenido) == normalizado),
        None,
    )
    if objetivo is None:
        objetivo = next((nota for nota in notas if texto_coincide(nota.contenido, limpio)), None)
    if objetivo is None:
        raise NotaNoEncontrada
    await borrar_nota(session, objetivo)
    return objetivo


async def obtener_lista(session: AsyncSession, lista_id: uuid.UUID, perfil_id: uuid.UUID) -> Lista:
    lista = await session.get(Lista, lista_id)
    if lista is None or lista.perfil_id != perfil_id:
        raise ListaNoEncontrada
    return lista


async def resolver_lista(
    session: AsyncSession,
    perfil_id: uuid.UUID,
    *,
    lista_id: uuid.UUID | None = None,
    nombre: str | None = None,
) -> Lista:
    if lista_id is not None:
        return await obtener_lista(session, lista_id, perfil_id)
    limpio = limpiar_texto(nombre or "")
    normalizado = normalizar_nombre_lista(limpio)
    if not normalizado:
        raise ListaNoEncontrada
    resultado = await session.execute(
        select(Lista).where(
            Lista.perfil_id == perfil_id,
            Lista.nombre_normalizado == normalizado,
        )
    )
    lista = resultado.scalar_one_or_none()
    if lista is None:
        raise ListaNoEncontrada
    return lista


async def _comprobar_nombre_lista_libre(
    session: AsyncSession,
    perfil_id: uuid.UUID,
    nombre_normalizado: str,
    *,
    excluir_id: uuid.UUID | None = None,
) -> None:
    consulta = select(Lista.id).where(
        Lista.perfil_id == perfil_id,
        Lista.nombre_normalizado == nombre_normalizado,
    )
    if excluir_id is not None:
        consulta = consulta.where(Lista.id != excluir_id)
    if await session.scalar(consulta) is not None:
        raise ListaDuplicada


async def crear_lista(session: AsyncSession, perfil_id: uuid.UUID, nombre: str) -> Lista:
    limpio = _texto_obligatorio(nombre, "El nombre de la Lista no puede estar vacío")
    normalizado = normalizar_nombre_lista(limpio)
    await _comprobar_nombre_lista_libre(session, perfil_id, normalizado)
    lista = Lista(
        id=uuid.uuid4(),
        perfil_id=perfil_id,
        nombre=limpio,
        nombre_normalizado=normalizado,
        creada_en=datetime.now(UTC),
    )
    session.add(lista)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ListaDuplicada from exc
    return lista


async def actualizar_lista(session: AsyncSession, lista: Lista, nombre: str) -> Lista:
    limpio = _texto_obligatorio(nombre, "El nombre de la Lista no puede estar vacío")
    normalizado = normalizar_nombre_lista(limpio)
    await _comprobar_nombre_lista_libre(
        session,
        lista.perfil_id,
        normalizado,
        excluir_id=lista.id,
    )
    lista.nombre = limpio
    lista.nombre_normalizado = normalizado
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ListaDuplicada from exc
    return lista


async def borrar_lista(session: AsyncSession, lista: Lista) -> None:
    await session.delete(lista)
    await session.commit()


async def listar_elementos(session: AsyncSession, lista_id: uuid.UUID) -> list[ElementoLista]:
    resultado = await session.execute(
        select(ElementoLista)
        .where(ElementoLista.lista_id == lista_id)
        .order_by(ElementoLista.posicion.asc(), ElementoLista.id.asc())
    )
    return list(resultado.scalars().all())


async def listar_listas(
    session: AsyncSession, perfil_id: uuid.UUID
) -> list[tuple[Lista, list[ElementoLista]]]:
    resultado = await session.execute(
        select(Lista)
        .where(Lista.perfil_id == perfil_id)
        .order_by(Lista.creada_en.desc(), Lista.nombre.asc(), Lista.id.asc())
    )
    listas = list(resultado.scalars().all())
    if not listas:
        return []
    ids = [lista.id for lista in listas]
    resultado_elementos = await session.execute(
        select(ElementoLista)
        .where(ElementoLista.lista_id.in_(ids))
        .order_by(
            ElementoLista.lista_id.asc(), ElementoLista.posicion.asc(), ElementoLista.id.asc()
        )
    )
    por_lista: dict[uuid.UUID, list[ElementoLista]] = {lista.id: [] for lista in listas}
    for elemento in resultado_elementos.scalars().all():
        por_lista[elemento.lista_id].append(elemento)
    return [(lista, por_lista[lista.id]) for lista in listas]


async def obtener_elemento(
    session: AsyncSession, lista_id: uuid.UUID, elemento_id: uuid.UUID
) -> ElementoLista:
    elemento = await session.get(ElementoLista, elemento_id)
    if elemento is None or elemento.lista_id != lista_id:
        raise ElementoNoEncontrado
    return elemento


async def buscar_elemento(
    session: AsyncSession,
    lista_id: uuid.UUID,
    *,
    elemento_id: uuid.UUID | None = None,
    texto: str | None = None,
) -> ElementoLista:
    if elemento_id is not None:
        return await obtener_elemento(session, lista_id, elemento_id)
    limpio = limpiar_texto(texto or "")
    if not limpio:
        raise ElementoNoEncontrado
    elementos = await listar_elementos(session, lista_id)
    normalizado = normalizar_texto(limpio)
    objetivo = next(
        (elemento for elemento in elementos if normalizar_texto(elemento.texto) == normalizado),
        None,
    )
    if objetivo is None:
        objetivo = next(
            (elemento for elemento in elementos if texto_coincide(elemento.texto, limpio)),
            None,
        )
    if objetivo is None:
        raise ElementoNoEncontrado
    return objetivo


async def crear_elemento(session: AsyncSession, lista_id: uuid.UUID, texto: str) -> ElementoLista:
    limpio = _texto_obligatorio(texto, "El elemento no puede estar vacío")
    maximo = await session.scalar(
        select(func.coalesce(func.max(ElementoLista.posicion), 0)).where(
            ElementoLista.lista_id == lista_id
        )
    )
    elemento = ElementoLista(
        id=uuid.uuid4(),
        lista_id=lista_id,
        texto=limpio,
        hecho=False,
        posicion=int(maximo or 0) + 1,
    )
    session.add(elemento)
    await session.commit()
    return elemento


async def actualizar_elemento(
    session: AsyncSession,
    elemento: ElementoLista,
    *,
    texto: str | None = None,
    hecho: bool | None = None,
) -> ElementoLista:
    if texto is not None:
        elemento.texto = _texto_obligatorio(texto, "El elemento no puede estar vacío")
    if hecho is not None:
        elemento.hecho = hecho
    await session.commit()
    return elemento


async def borrar_elemento(session: AsyncSession, elemento: ElementoLista) -> None:
    await session.delete(elemento)
    await session.commit()


class ServicioNotasListas:
    """Fachada de herramientas: abre una sesión por operación filtrada por Perfil."""

    def __init__(
        self,
        *,
        sessionmaker: async_sessionmaker[AsyncSession],
        perfil_id: uuid.UUID,
    ) -> None:
        self._sessionmaker = sessionmaker
        self._perfil_id = perfil_id

    async def crear_nota(self, contenido: str) -> Nota:
        async with self._sessionmaker() as session:
            return await crear_nota(session, self._perfil_id, contenido)

    async def listar_notas(self) -> list[Nota]:
        async with self._sessionmaker() as session:
            return await listar_notas(session, self._perfil_id)

    async def buscar_notas(self, consulta: str) -> list[Nota]:
        async with self._sessionmaker() as session:
            return await buscar_notas(session, self._perfil_id, consulta)

    async def borrar_nota(
        self, *, nota_id: uuid.UUID | None = None, texto: str | None = None
    ) -> Nota:
        async with self._sessionmaker() as session:
            return await borrar_nota_por_referencia(
                session,
                self._perfil_id,
                nota_id=nota_id,
                texto=texto,
            )

    async def crear_lista(self, nombre: str) -> Lista:
        async with self._sessionmaker() as session:
            return await crear_lista(session, self._perfil_id, nombre)

    async def listar_listas(self) -> list[tuple[Lista, list[ElementoLista]]]:
        async with self._sessionmaker() as session:
            return await listar_listas(session, self._perfil_id)

    async def borrar_lista(
        self, *, lista_id: uuid.UUID | None = None, nombre: str | None = None
    ) -> Lista:
        async with self._sessionmaker() as session:
            lista = await resolver_lista(session, self._perfil_id, lista_id=lista_id, nombre=nombre)
            await borrar_lista(session, lista)
            return lista

    async def anadir_elemento(
        self,
        *,
        lista_id: uuid.UUID | None = None,
        nombre: str | None = None,
        texto: str,
    ) -> tuple[Lista, ElementoLista]:
        async with self._sessionmaker() as session:
            lista = await resolver_lista(session, self._perfil_id, lista_id=lista_id, nombre=nombre)
            elemento = await crear_elemento(session, lista.id, texto)
            return lista, elemento

    async def quitar_elemento(
        self,
        *,
        lista_id: uuid.UUID | None = None,
        nombre: str | None = None,
        elemento_id: uuid.UUID | None = None,
        texto: str | None = None,
    ) -> tuple[Lista, ElementoLista]:
        async with self._sessionmaker() as session:
            lista = await resolver_lista(session, self._perfil_id, lista_id=lista_id, nombre=nombre)
            elemento = await buscar_elemento(
                session, lista.id, elemento_id=elemento_id, texto=texto
            )
            await borrar_elemento(session, elemento)
            return lista, elemento

    async def marcar_elemento(
        self,
        *,
        hecho: bool,
        lista_id: uuid.UUID | None = None,
        nombre: str | None = None,
        elemento_id: uuid.UUID | None = None,
        texto: str | None = None,
    ) -> tuple[Lista, ElementoLista]:
        async with self._sessionmaker() as session:
            lista = await resolver_lista(session, self._perfil_id, lista_id=lista_id, nombre=nombre)
            elemento = await buscar_elemento(
                session, lista.id, elemento_id=elemento_id, texto=texto
            )
            actualizado = await actualizar_elemento(session, elemento, hecho=hecho)
            return lista, actualizado

    async def listar_elementos(
        self, *, lista_id: uuid.UUID | None = None, nombre: str | None = None
    ) -> tuple[Lista, list[ElementoLista]]:
        async with self._sessionmaker() as session:
            lista = await resolver_lista(session, self._perfil_id, lista_id=lista_id, nombre=nombre)
            elementos = await listar_elementos(session, lista.id)
            return lista, elementos
