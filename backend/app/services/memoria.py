"""Servicio de Recuerdos: extracción en segundo plano, fusión, persistencia y recuperación."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import bindparam, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.recuerdos import (
    OperacionRecuerdo,
    PlanRecuerdo,
    RecuerdoDominio,
    limpiar_contenido,
    normalizar_contenido,
    planificar_operacion,
    seleccionar_por_presupuesto,
)
from app.logging import log_event
from app.models import Recuerdo
from app.observability.metricas import MetricasTurno
from app.observability.trazas import (
    OPERACION_BUSCAR_MEMORIA,
    SPAN_MEMORIA_EXTRAER,
    SPAN_MEMORIA_RECUPERAR,
    TRAZAS_NOOP,
    Trazas,
)
from app.providers.openai_provider import ProveedorError
from app.providers.runtime import (
    ProveedorResuelto,
    completar_chat_estructurado,
    crear_embeddings,
)

ESQUEMA_EXTRACCION: dict[str, Any] = {
    "type": "object",
    "properties": {
        "operaciones": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "accion": {
                        "type": "string",
                        "enum": ["guardar", "actualizar", "olvidar"],
                    },
                    "contenido": {"type": ["string", "null"]},
                    "id": {"type": ["string", "null"]},
                    "contenido_anterior": {"type": ["string", "null"]},
                    "critico": {"type": ["boolean", "null"]},
                },
                "required": [
                    "accion",
                    "contenido",
                    "id",
                    "contenido_anterior",
                    "critico",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["operaciones"],
    "additionalProperties": False,
}

_ACCIONES = {
    "guardar": "guardar",
    "guardar_recuerdo": "guardar",
    "add": "guardar",
    "create": "guardar",
    "remember": "guardar",
    "nuevo": "guardar",
    "nueva": "guardar",
    "alta": "guardar",
    "actualizar": "actualizar",
    "update": "actualizar",
    "editar": "actualizar",
    "edit": "actualizar",
    "modificar": "actualizar",
    "fusionar": "actualizar",
    "merge": "actualizar",
    "olvidar": "olvidar",
    "forget": "olvidar",
    "delete": "olvidar",
    "remove": "olvidar",
    "borrar": "olvidar",
    "eliminar": "olvidar",
    "baja": "olvidar",
}


def _accion_normalizada(valor: object, por_defecto: str | None = None) -> str | None:
    if isinstance(valor, str):
        clave = normalizar_contenido(valor)
        if clave in _ACCIONES:
            return _ACCIONES[clave]
    return por_defecto


def _uuid_o_none(valor: object) -> uuid.UUID | None:
    if isinstance(valor, uuid.UUID):
        return valor
    if isinstance(valor, str) and valor.strip():
        try:
            return uuid.UUID(valor.strip())
        except ValueError:
            return None
    return None


def _texto_o_none(valor: object) -> str | None:
    if isinstance(valor, str):
        limpio = limpiar_contenido(valor)
        return limpio or None
    return None


def _operacion_desde_dict(
    item: dict[str, Any], *, accion_por_defecto: str | None = None
) -> OperacionRecuerdo | None:
    accion = _accion_normalizada(item.get("accion") or item.get("op") or item.get("tipo"))
    if accion is None:
        accion = accion_por_defecto
    if accion is None:
        return None
    contenido = _texto_o_none(
        item.get("contenido")
        or item.get("texto")
        or item.get("content")
        or item.get("memory")
        or item.get("recuerdo")
    )
    contenido_anterior = _texto_o_none(
        item.get("contenido_anterior")
        or item.get("anterior")
        or item.get("old")
        or item.get("antes")
    )
    critico_valor = item.get("critico")
    critico = critico_valor if isinstance(critico_valor, bool) else None
    recuerdo_id = _uuid_o_none(item.get("id") or item.get("recuerdo_id") or item.get("memory_id"))
    if accion in {"guardar", "actualizar"} and contenido is None:
        return None
    if (
        accion == "olvidar"
        and contenido is None
        and recuerdo_id is None
        and contenido_anterior is None
    ):
        return None
    return OperacionRecuerdo(
        accion=accion,  # type: ignore[arg-type]
        contenido=contenido,
        id=recuerdo_id,
        contenido_anterior=contenido_anterior,
        critico=critico,
    )


def parsear_operaciones(bruto: str) -> list[OperacionRecuerdo]:
    """Interpreta la salida estructurada del Proveedor con tolerancia a formatos equivalentes."""
    texto = bruto.strip()
    if texto.startswith("```"):
        texto = texto.strip("`")
        if "\n" in texto:
            primera, resto = texto.split("\n", 1)
            if primera.strip().lower() in {"json", ""}:
                texto = resto
        texto = texto.strip()
    if not texto:
        raise ValueError("Salida de extracción vacía")
    datos = json.loads(texto)
    if not isinstance(datos, dict):
        raise ValueError("La salida de extracción debe ser un objeto JSON")

    operaciones: list[OperacionRecuerdo] = []

    def agregar_lista(valor: object, accion_por_defecto: str | None) -> None:
        if not isinstance(valor, list):
            return
        for elemento in valor:
            if isinstance(elemento, str):
                contenido = _texto_o_none(elemento)
                if contenido is not None and accion_por_defecto is not None:
                    operaciones.append(
                        OperacionRecuerdo(
                            accion=accion_por_defecto,  # type: ignore[arg-type]
                            contenido=contenido,
                        )
                    )
            elif isinstance(elemento, dict):
                operacion = _operacion_desde_dict(elemento, accion_por_defecto=accion_por_defecto)
                if operacion is not None:
                    operaciones.append(operacion)

    agregar_lista(datos.get("operaciones"), None)
    agregar_lista(datos.get("recuerdos"), None)
    agregar_lista(datos.get("memorias"), None)
    agregar_lista(datos.get("cambios"), None)
    agregar_lista(datos.get("altas") or datos.get("guardar"), "guardar")
    agregar_lista(datos.get("actualizaciones") or datos.get("actualizar"), "actualizar")
    agregar_lista(datos.get("bajas") or datos.get("olvidar"), "olvidar")
    return operaciones


def _mensajes_extraccion(
    *,
    idioma: str,
    texto_usuario: str,
    texto_asistente: str,
    existentes: list[Recuerdo],
) -> list[dict[str, str]]:
    if existentes:
        listado = "\n".join(
            f"- id={recuerdo.id} | critico={'true' if recuerdo.critico else 'false'} | "
            f"{recuerdo.contenido}"
            for recuerdo in existentes
        )
    else:
        listado = "(ninguno)" if idioma != "en" else "(none)"
    if idioma == "en":
        system = (
            "You maintain the long-term memories of Vox about the User. Extract only stable, "
            "useful facts or preferences about the User (for example their name, tastes, "
            "allergies or important relationships), never transient details, questions or "
            "assistant statements. If a new fact repeats or contradicts an existing memory, "
            "propose actualizar with its existing id instead of creating a duplicate; if the "
            "User asks to forget something, propose olvidar with its id. Mark the User's name "
            "and allergies as critico=true. Return only the JSON object matching the schema: "
            "operaciones with accion guardar|actualizar|olvidar, contenido, id (for "
            "actualizar/olvidar if known), contenido_anterior and critico."
        )
        etiqueta_existentes = "Existing memories"
        etiqueta_turno = "New turn"
        etiqueta_usuario = "User"
        etiqueta_vox = "Vox"
    else:
        system = (
            "Mantienes los Recuerdos a largo plazo de Vox sobre el Usuario. Extrae solo hechos "
            "o preferencias estables y útiles sobre el Usuario (por ejemplo su nombre, gustos, "
            "alergias o relaciones importantes), nunca detalles pasajeros, preguntas ni frases "
            "del asistente. Si un hecho nuevo repite o contradice un Recuerdo existente, "
            "propón actualizar con su id existente en lugar de duplicarlo; si el Usuario pide "
            "olvidar algo, propón olvidar con su id. Marca el nombre y las alergias del Usuario "
            "con critico=true. Devuelve solo el objeto JSON conforme al esquema: operaciones "
            "con accion guardar|actualizar|olvidar, contenido, id (para actualizar/olvidar si "
            "se conoce), contenido_anterior y critico."
        )
        etiqueta_existentes = "Recuerdos existentes"
        etiqueta_turno = "Turno nuevo"
        etiqueta_usuario = "Usuario"
        etiqueta_vox = "Vox"
    partes = [f"{etiqueta_existentes}:\n{listado}"]
    lineas_turno = [f"{etiqueta_usuario}: {texto_usuario}"]
    if texto_asistente:
        lineas_turno.append(f"{etiqueta_vox}: {texto_asistente}")
    partes.append(f"{etiqueta_turno}:\n" + "\n".join(lineas_turno))
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "\n\n".join(partes)},
    ]


def _a_dominio(recuerdo: Recuerdo) -> RecuerdoDominio:
    return RecuerdoDominio(
        id=recuerdo.id,
        contenido=recuerdo.contenido,
        embedding=tuple(recuerdo.embedding) if recuerdo.embedding is not None else None,
        critico=recuerdo.critico,
    )


class ServicioRecuerdos:
    """Orquesta extracción, fusión, guardado explícito y recuperación de Recuerdos."""

    def __init__(
        self,
        *,
        sessionmaker: async_sessionmaker[AsyncSession],
        perfil_id: uuid.UUID,
        proveedor: ProveedorResuelto,
        umbral_similitud: float,
        top_k: int,
        presupuesto_tokens: int,
        timeout_seconds: float = 60.0,
        trazas: Trazas | None = None,
    ) -> None:
        self._sessionmaker = sessionmaker
        self._perfil_id = perfil_id
        self._proveedor = proveedor
        self._umbral = umbral_similitud
        self._top_k = top_k
        self._presupuesto_tokens = presupuesto_tokens
        self._timeout_seconds = timeout_seconds
        self._trazas = trazas if trazas is not None else TRAZAS_NOOP

    async def _embeber_textos(
        self,
        textos: list[str],
        *,
        metricas: MetricasTurno | None = None,
        proposito: str | None = None,
    ) -> list[list[float]] | None:
        if not textos:
            return []
        if not self._proveedor.capacidades.embeddings:
            return None
        try:
            vectores = await crear_embeddings(
                self._proveedor,
                textos,
                timeout_seconds=self._timeout_seconds,
                metricas=metricas,
                trazas=self._trazas,
                proposito=proposito,
            )
        except Exception as exc:
            codigo = exc.code if isinstance(exc, ProveedorError) else None
            log_event(
                "memory_embedding_failed",
                level="warning",
                perfil_id=str(self._perfil_id),
                error_type=type(exc).__name__,
                code=codigo,
            )
            return None
        if len(vectores) != len(textos):
            log_event(
                "memory_embedding_invalid",
                level="warning",
                perfil_id=str(self._perfil_id),
            )
            return None
        return vectores

    async def _cargar_filas(self, session: AsyncSession) -> list[Recuerdo]:
        resultado = await session.execute(
            select(Recuerdo)
            .where(Recuerdo.perfil_id == self._perfil_id)
            .order_by(
                Recuerdo.actualizado_en.desc(),
                Recuerdo.creado_en.desc(),
                Recuerdo.id.asc(),
            )
        )
        return list(resultado.scalars().all())

    async def _ejecutar_plan(
        self,
        session: AsyncSession,
        plan: PlanRecuerdo,
        dominio: list[RecuerdoDominio],
        por_id: dict[uuid.UUID, Recuerdo],
        *,
        origen_turno_id: uuid.UUID | None,
        ahora: datetime,
    ) -> Recuerdo | None:
        if plan.accion == "sin_cambio":
            return por_id.get(plan.id) if plan.id is not None else None
        if plan.accion == "crear":
            if plan.contenido is None:
                return None
            nuevo = Recuerdo(
                id=uuid.uuid4(),
                perfil_id=self._perfil_id,
                contenido=plan.contenido,
                contenido_normalizado=normalizar_contenido(plan.contenido),
                embedding=list(plan.embedding) if plan.embedding is not None else None,
                critico=plan.critico,
                origen_turno_id=origen_turno_id,
                creado_en=ahora,
                actualizado_en=ahora,
            )
            session.add(nuevo)
            por_id[nuevo.id] = nuevo
            dominio.append(_a_dominio(nuevo))
            return nuevo
        if plan.accion in {"actualizar", "fusionar"}:
            if plan.id is None:
                return None
            fila = por_id.get(plan.id)
            if fila is None:
                return None
            contenido_anterior = fila.contenido
            contenido_nuevo = plan.contenido if plan.contenido is not None else fila.contenido
            cambio_contenido = normalizar_contenido(contenido_anterior) != normalizar_contenido(
                contenido_nuevo
            )
            fila.contenido = contenido_nuevo
            fila.contenido_normalizado = normalizar_contenido(contenido_nuevo)
            fila.critico = plan.critico
            if plan.embedding is not None:
                fila.embedding = list(plan.embedding)
            elif cambio_contenido:
                fila.embedding = None
            if fila.origen_turno_id is None and origen_turno_id is not None:
                fila.origen_turno_id = origen_turno_id
            fila.actualizado_en = ahora
            for indice, recuerdo in enumerate(dominio):
                if recuerdo.id == fila.id:
                    dominio[indice] = _a_dominio(fila)
                    break
            return fila
        if plan.accion == "olvidar":
            if plan.id is None:
                return None
            fila = por_id.pop(plan.id, None)
            if fila is None:
                return None
            await session.delete(fila)
            dominio[:] = [recuerdo for recuerdo in dominio if recuerdo.id != plan.id]
            return fila
        return None

    async def guardar(
        self,
        contenido: str,
        *,
        origen_turno_id: uuid.UUID | None = None,
        critico: bool | None = None,
        metricas: MetricasTurno | None = None,
    ) -> Recuerdo:
        limpio = limpiar_contenido(contenido)
        if not limpio:
            raise ValueError("El Recuerdo no puede estar vacío")
        vectores = await self._embeber_textos([limpio], metricas=metricas, proposito="guardado")
        embedding = tuple(vectores[0]) if vectores else None
        ahora = datetime.now(UTC)
        async with self._sessionmaker() as session:
            filas = await self._cargar_filas(session)
            dominio = [_a_dominio(fila) for fila in filas]
            por_id = {fila.id: fila for fila in filas}
            plan = planificar_operacion(
                dominio,
                OperacionRecuerdo(
                    accion="guardar",
                    contenido=limpio,
                    critico=critico,
                    embedding=embedding,
                ),
                self._umbral,
            )
            resultado = await self._ejecutar_plan(
                session,
                plan,
                dominio,
                por_id,
                origen_turno_id=origen_turno_id,
                ahora=ahora,
            )
            await session.commit()
            if resultado is None:
                raise RuntimeError("No se pudo guardar el Recuerdo")
            return resultado

    async def olvidar(
        self,
        contenido: str | None = None,
        *,
        recuerdo_id: uuid.UUID | None = None,
        contenido_anterior: str | None = None,
        metricas: MetricasTurno | None = None,
    ) -> Recuerdo | None:
        texto = limpiar_contenido(contenido or contenido_anterior or "")
        vectores = (
            await self._embeber_textos([texto], metricas=metricas, proposito="olvido")
            if texto
            else None
        )
        embedding = tuple(vectores[0]) if vectores else None
        ahora = datetime.now(UTC)
        async with self._sessionmaker() as session:
            filas = await self._cargar_filas(session)
            dominio = [_a_dominio(fila) for fila in filas]
            por_id = {fila.id: fila for fila in filas}
            plan = planificar_operacion(
                dominio,
                OperacionRecuerdo(
                    accion="olvidar",
                    contenido=texto or None,
                    id=recuerdo_id,
                    contenido_anterior=limpiar_contenido(contenido_anterior)
                    if contenido_anterior
                    else None,
                    embedding=embedding,
                ),
                self._umbral,
            )
            if plan.accion != "olvidar":
                return None
            resultado = await self._ejecutar_plan(
                session,
                plan,
                dominio,
                por_id,
                origen_turno_id=None,
                ahora=ahora,
            )
            await session.commit()
            return resultado

    async def _aplicar_operaciones(
        self,
        operaciones: list[OperacionRecuerdo],
        *,
        origen_turno_id: uuid.UUID | None,
        metricas: MetricasTurno | None = None,
    ) -> dict[str, int]:
        textos = list(
            dict.fromkeys(
                texto
                for operacion in operaciones
                for texto in (
                    _texto_o_none(operacion.contenido),
                    _texto_o_none(operacion.contenido_anterior),
                )
                if texto is not None
            )
        )
        vectores = (
            await self._embeber_textos(textos, metricas=metricas, proposito="extraccion")
            if textos
            else []
        )
        mapa = dict(zip(textos, vectores, strict=True)) if vectores else {}
        ahora = datetime.now(UTC)
        conteo = {"altas": 0, "actualizaciones": 0, "bajas": 0}
        async with self._sessionmaker() as session:
            filas = await self._cargar_filas(session)
            dominio = [_a_dominio(fila) for fila in filas]
            por_id = {fila.id: fila for fila in filas}
            for operacion in operaciones:
                texto_contenido = _texto_o_none(operacion.contenido)
                texto_anterior = _texto_o_none(operacion.contenido_anterior)
                vector = None
                if texto_contenido is not None:
                    vector = mapa.get(texto_contenido)
                if vector is None and texto_anterior is not None:
                    vector = mapa.get(texto_anterior)
                operacion_con_embedding = OperacionRecuerdo(
                    accion=operacion.accion,
                    contenido=texto_contenido,
                    id=operacion.id,
                    contenido_anterior=texto_anterior,
                    critico=operacion.critico,
                    embedding=tuple(vector) if vector is not None else None,
                )
                plan = planificar_operacion(dominio, operacion_con_embedding, self._umbral)
                resultado = await self._ejecutar_plan(
                    session,
                    plan,
                    dominio,
                    por_id,
                    origen_turno_id=origen_turno_id,
                    ahora=ahora,
                )
                if resultado is None:
                    continue
                if plan.accion == "crear":
                    conteo["altas"] += 1
                elif plan.accion in {"actualizar", "fusionar"}:
                    conteo["actualizaciones"] += 1
                elif plan.accion == "olvidar":
                    conteo["bajas"] += 1
            await session.commit()
        return conteo

    async def extraer_de_turno(
        self,
        *,
        turno_id: uuid.UUID,
        texto_usuario: str,
        texto_asistente: str,
        idioma: str,
        metricas: MetricasTurno | None = None,
        conversacion_id: str | None = None,
    ) -> None:
        """Tarea en segundo plano: extrae y aplica cambios; nunca propaga fallos al Turno.

        Exporta `vox.memory.extract` como hijo del Turno que la originó (el contexto OTel
        viaja con `asyncio.create_task` aunque el Turno ya haya cerrado), con la llamada
        estructurada `gen_ai.client.inference` y los embeddings como hijos.
        """
        if not (texto_usuario.strip() or texto_asistente.strip()):
            return
        altas = 0
        actualizaciones = 0
        bajas = 0
        atributos: dict[str, Any] = {
            "gen_ai.conversation.id": conversacion_id,
            "vox.turno_id": str(turno_id),
        }
        with self._trazas.abrir_span(
            SPAN_MEMORIA_EXTRAER, atributos=atributos, tipo="interno"
        ) as span:
            try:
                async with self._sessionmaker() as session:
                    existentes = await self._cargar_filas(session)
                mensajes = _mensajes_extraccion(
                    idioma=idioma,
                    texto_usuario=texto_usuario,
                    texto_asistente=texto_asistente,
                    existentes=existentes,
                )
                bruto = await completar_chat_estructurado(
                    self._proveedor,
                    mensajes,
                    nombre_esquema="extraccion_recuerdos",
                    esquema=ESQUEMA_EXTRACCION,
                    timeout_seconds=self._timeout_seconds,
                    metricas=metricas,
                    operacion="extraccion",
                    trazas=self._trazas,
                    conversacion_id=conversacion_id,
                )
                operaciones = parsear_operaciones(bruto)
                if operaciones:
                    conteo = await self._aplicar_operaciones(
                        operaciones, origen_turno_id=turno_id, metricas=metricas
                    )
                    altas = conteo["altas"]
                    actualizaciones = conteo["actualizaciones"]
                    bajas = conteo["bajas"]
            except Exception as exc:
                if isinstance(exc, ProveedorError):
                    codigo: str = exc.code
                elif isinstance(exc, ValueError):
                    codigo = "salida_invalida"
                else:
                    codigo = "error_interno"
                span.marcar_error(codigo)
                log_event(
                    "memory_extraction_failed",
                    level="warning",
                    perfil_id=str(self._perfil_id),
                    turno_id=str(turno_id),
                    error_type=type(exc).__name__,
                    code=exc.code if isinstance(exc, ProveedorError) else None,
                )
            finally:
                span.poner("vox.memory.altas", altas)
                span.poner("vox.memory.actualizaciones", actualizaciones)
                span.poner("vox.memory.bajas", bajas)
                span.poner_duracion("vox.memory.duracion_ms")

    async def recuperar(
        self, consulta: str, *, metricas: MetricasTurno | None = None
    ) -> list[Recuerdo]:
        """Top-k relevantes por pgvector más críticos; si falla, recientes con presupuesto.

        Exporta un span `gen_ai.memory.client` (`search_memory`) hijo del Turno con
        top-k, modo (`vectorial`/`fallback`), Recuerdos recuperados/inyectados,
        fallback y duración; el embedding de la consulta es un span hijo.
        """
        modo = "ninguna"
        fallback = False
        motivo: str | None = None
        resultado_span = "ok"
        cantidad = 0
        atributos: dict[str, Any] = {
            "gen_ai.operation.name": OPERACION_BUSCAR_MEMORIA,
            "gen_ai.memory.store.id": str(self._perfil_id),
            "vox.memory.top_k": self._top_k,
        }
        with self._trazas.abrir_span(
            SPAN_MEMORIA_RECUPERAR, atributos=atributos, tipo="interno"
        ) as span:
            try:
                vector: list[float] | None = None
                if self._proveedor.capacidades.embeddings:
                    vectores = await self._embeber_textos(
                        [consulta], metricas=metricas, proposito="recuperacion"
                    )
                    if vectores:
                        vector = vectores[0]
                if vector is not None:
                    try:
                        async with self._sessionmaker() as session:
                            parametro = bindparam("query_embedding", vector, type_=Vector())
                            distancia = Recuerdo.embedding.cosine_distance(parametro)
                            resultado = await session.execute(
                                select(Recuerdo)
                                .where(
                                    Recuerdo.perfil_id == self._perfil_id,
                                    Recuerdo.embedding.is_not(None),
                                )
                                .order_by(
                                    distancia,
                                    Recuerdo.actualizado_en.desc(),
                                    Recuerdo.id.asc(),
                                )
                                .limit(self._top_k)
                            )
                            relevantes = list(resultado.scalars().all())
                            resultado_criticos = await session.execute(
                                select(Recuerdo)
                                .where(
                                    Recuerdo.perfil_id == self._perfil_id,
                                    Recuerdo.critico.is_(True),
                                )
                                .order_by(Recuerdo.actualizado_en.desc(), Recuerdo.id.asc())
                            )
                            criticos = list(resultado_criticos.scalars().all())
                        combinados = list(relevantes)
                        vistos = {recuerdo.id for recuerdo in combinados}
                        for critico in criticos:
                            if critico.id not in vistos:
                                combinados.append(critico)
                                vistos.add(critico.id)
                        if combinados:
                            modo = "vectorial"
                            cantidad = len(combinados)
                            if metricas is not None:
                                metricas.anotar_recuperacion(recuerdos=cantidad, modo="vectorial")
                            return combinados
                        motivo = "vacio"
                    except Exception as exc:
                        motivo = "pgvector"
                        log_event(
                            "memory_retrieval_failed",
                            level="warning",
                            perfil_id=str(self._perfil_id),
                            error_type=type(exc).__name__,
                        )
                elif not self._proveedor.capacidades.embeddings:
                    motivo = "sin_embeddings"
                else:
                    motivo = "embeddings"
                modo = "fallback"
                fallback = True
                async with self._sessionmaker() as session:
                    filas = await self._cargar_filas(session)
                indices = seleccionar_por_presupuesto(
                    [fila.contenido for fila in filas], self._presupuesto_tokens
                )
                resultado_fallback = [filas[indice] for indice in indices]
                cantidad = len(resultado_fallback)
                if metricas is not None:
                    metricas.anotar_recuperacion(recuerdos=cantidad, modo="fallback")
                return resultado_fallback
            except Exception as exc:
                resultado_span = "error"
                codigo = exc.code if isinstance(exc, ProveedorError) else "error_interno"
                span.marcar_error(codigo)
                raise
            finally:
                span.poner("gen_ai.memory.record.count", cantidad)
                span.poner("vox.memory.inyectados", cantidad)
                span.poner("vox.memory.modo", modo)
                span.poner("vox.memory.fallback", fallback)
                span.poner("vox.memory.resultado", resultado_span)
                span.poner_si("vox.memory.fallback_motivo", motivo)
                span.poner_duracion("vox.memory.duracion_ms")
