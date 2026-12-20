"""Reglas puras de Recuerdos: normalización, similitud, fusión y presupuesto de tokens."""

from __future__ import annotations

import math
import unicodedata
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

AccionRecuerdo = Literal["guardar", "actualizar", "olvidar"]
AccionPlan = Literal["crear", "actualizar", "fusionar", "olvidar", "sin_cambio"]

_PISTAS_CRITICAS = (
    "nombre",
    "name",
    "me llamo",
    "se llama",
    "llamame",
    "call me",
    "alergi",
    "allerg",
)

_PALABRAS_VACIAS = frozenset(
    {
        "a",
        "al",
        "algo",
        "de",
        "del",
        "el",
        "en",
        "es",
        "esta",
        "la",
        "las",
        "lo",
        "los",
        "me",
        "mi",
        "mis",
        "que",
        "se",
        "soy",
        "su",
        "sus",
        "un",
        "una",
        "unos",
        "unas",
        "usuario",
        "user",
        "the",
        "to",
        "of",
        "is",
        "my",
        "i",
        "am",
        "an",
        "and",
    }
)


@dataclass(frozen=True)
class RecuerdoDominio:
    """Representación pura de un Recuerdo para aplicar reglas de dominio."""

    id: uuid.UUID
    contenido: str
    embedding: tuple[float, ...] | None = None
    critico: bool = False


@dataclass(frozen=True)
class OperacionRecuerdo:
    """Propuesta de alta, actualización o baja de un Recuerdo."""

    accion: AccionRecuerdo
    contenido: str | None = None
    id: uuid.UUID | None = None
    contenido_anterior: str | None = None
    critico: bool | None = None
    embedding: tuple[float, ...] | None = None


@dataclass(frozen=True)
class PlanRecuerdo:
    """Resultado puro de resolver una operación contra los Recuerdos existentes."""

    accion: AccionPlan
    id: uuid.UUID | None = None
    contenido: str | None = None
    critico: bool = False
    embedding: tuple[float, ...] | None = None


def normalizar_contenido(texto: str) -> str:
    """Normaliza para comparar: sin acentos, minúsculas, sin signos y con espacios simples."""
    descompuesto = unicodedata.normalize("NFKD", texto)
    sin_acentos = "".join(
        caracter for caracter in descompuesto if not unicodedata.combining(caracter)
    )
    caracteres = [caracter if caracter.isalnum() else " " for caracter in sin_acentos.casefold()]
    return " ".join("".join(caracteres).split())


def limpiar_contenido(texto: str) -> str:
    """Conserva el texto visible del Recuerdo con espacios normalizados."""
    return " ".join(texto.split())


def es_critico(contenido: str) -> bool:
    """Marca como críticos los Recuerdos que siempre deben recuperarse (nombre, alergias)."""
    normalizado = normalizar_contenido(contenido)
    return any(pista in normalizado for pista in _PISTAS_CRITICAS)


def similitud_coseno(a: Sequence[float], b: Sequence[float]) -> float:
    """Similitud coseno entre dos vectores; 0.0 si alguno es nulo."""
    if len(a) != len(b):
        raise ValueError("Los vectores deben tener la misma dimensión")
    if not a:
        return 0.0
    producto = math.fsum(x * y for x, y in zip(a, b, strict=True))
    norma_a = math.sqrt(math.fsum(x * x for x in a))
    norma_b = math.sqrt(math.fsum(y * y for y in b))
    if norma_a == 0.0 or norma_b == 0.0:
        return 0.0
    return max(-1.0, min(1.0, producto / (norma_a * norma_b)))


def _tokens(texto_normalizado: str) -> set[str]:
    tokens: set[str] = set()
    for token in texto_normalizado.split():
        if len(token) <= 1 or token in _PALABRAS_VACIAS:
            continue
        raiz = token[:-1] if len(token) > 3 and token[-1] in "aeo" else token
        tokens.add(raiz)
    return tokens


def coincidencia_textual(a: str, b: str) -> bool:
    """Coincidencia léxica tolerante para olvidos explícitos sin embeddings fiables."""
    normalizado_a = normalizar_contenido(a)
    normalizado_b = normalizar_contenido(b)
    if not normalizado_a or not normalizado_b:
        return False
    if normalizado_a == normalizado_b:
        return True
    if normalizado_a in normalizado_b or normalizado_b in normalizado_a:
        return True
    tokens_a = _tokens(normalizado_a)
    tokens_b = _tokens(normalizado_b)
    if not tokens_a or not tokens_b:
        return False
    interseccion = len(tokens_a & tokens_b)
    return interseccion / min(len(tokens_a), len(tokens_b)) >= 0.6


def _buscar_exacto(existentes: Sequence[RecuerdoDominio], texto: str) -> RecuerdoDominio | None:
    normalizado = normalizar_contenido(texto)
    if not normalizado:
        return None
    for recuerdo in existentes:
        if normalizar_contenido(recuerdo.contenido) == normalizado:
            return recuerdo
    return None


def _buscar_lexical(existentes: Sequence[RecuerdoDominio], texto: str) -> RecuerdoDominio | None:
    for recuerdo in existentes:
        if coincidencia_textual(texto, recuerdo.contenido):
            return recuerdo
    return None


def _buscar_por_similitud(
    existentes: Sequence[RecuerdoDominio],
    embedding: Sequence[float] | None,
    umbral: float,
) -> RecuerdoDominio | None:
    if embedding is None:
        return None
    mejor: RecuerdoDominio | None = None
    mejor_similitud = umbral
    for recuerdo in existentes:
        if recuerdo.embedding is None or len(recuerdo.embedding) != len(embedding):
            continue
        similitud = similitud_coseno(embedding, recuerdo.embedding)
        if similitud >= umbral and (mejor is None or similitud > mejor_similitud):
            mejor = recuerdo
            mejor_similitud = similitud
    return mejor


def _por_id(
    existentes: Sequence[RecuerdoDominio], recuerdo_id: uuid.UUID | None
) -> RecuerdoDominio | None:
    if recuerdo_id is None:
        return None
    for recuerdo in existentes:
        if recuerdo.id == recuerdo_id:
            return recuerdo
    return None


def _critico_final(contenido: str, explicito: bool | None, *existentes: bool) -> bool:
    """Los nombres y alergias siempre son críticos; un true explícito también se respeta."""
    return es_critico(contenido) or bool(explicito) or any(existentes)


def planificar_operacion(
    existentes: Sequence[RecuerdoDominio],
    operacion: OperacionRecuerdo,
    umbral_similitud: float,
) -> PlanRecuerdo:
    """Resuelve una operación contra los Recuerdos existentes sin tocar la base de datos."""
    if operacion.accion == "guardar":
        contenido = limpiar_contenido(operacion.contenido or "")
        if not contenido:
            return PlanRecuerdo(accion="sin_cambio")
        exacto = _buscar_exacto(existentes, contenido)
        if exacto is not None:
            critico = _critico_final(contenido, operacion.critico, exacto.critico)
            embedding = exacto.embedding if exacto.embedding is not None else operacion.embedding
            return PlanRecuerdo(
                accion="fusionar",
                id=exacto.id,
                contenido=exacto.contenido,
                critico=critico,
                embedding=embedding,
            )
        similar = _buscar_por_similitud(existentes, operacion.embedding, umbral_similitud)
        if similar is not None:
            critico = _critico_final(contenido, operacion.critico, similar.critico)
            return PlanRecuerdo(
                accion="fusionar",
                id=similar.id,
                contenido=contenido,
                critico=critico,
                embedding=operacion.embedding,
            )
        critico = _critico_final(contenido, operacion.critico)
        return PlanRecuerdo(
            accion="crear",
            contenido=contenido,
            critico=critico,
            embedding=operacion.embedding,
        )

    if operacion.accion == "actualizar":
        contenido = limpiar_contenido(operacion.contenido or "")
        objetivo = _por_id(existentes, operacion.id)
        if objetivo is None and operacion.contenido_anterior:
            objetivo = _buscar_exacto(existentes, operacion.contenido_anterior)
            if objetivo is None:
                objetivo = _buscar_lexical(existentes, operacion.contenido_anterior)
        if objetivo is None and contenido:
            objetivo = _buscar_exacto(existentes, contenido)
            if objetivo is None:
                objetivo = _buscar_por_similitud(existentes, operacion.embedding, umbral_similitud)
        if objetivo is None:
            if not contenido:
                return PlanRecuerdo(accion="sin_cambio")
            critico = _critico_final(contenido, operacion.critico)
            return PlanRecuerdo(
                accion="crear",
                contenido=contenido,
                critico=critico,
                embedding=operacion.embedding,
            )
        if not contenido:
            return PlanRecuerdo(accion="sin_cambio")
        critico = _critico_final(contenido, operacion.critico, objetivo.critico)
        mismo_contenido = normalizar_contenido(contenido) == normalizar_contenido(
            objetivo.contenido
        )
        if mismo_contenido and critico == objetivo.critico:
            return PlanRecuerdo(
                accion="sin_cambio",
                id=objetivo.id,
                contenido=objetivo.contenido,
                critico=objetivo.critico,
                embedding=objetivo.embedding,
            )
        embedding = operacion.embedding
        if embedding is None and mismo_contenido:
            embedding = objetivo.embedding
        return PlanRecuerdo(
            accion="actualizar",
            id=objetivo.id,
            contenido=contenido,
            critico=critico,
            embedding=embedding,
        )

    # olvidar
    objetivo = _por_id(existentes, operacion.id)
    if objetivo is None and operacion.contenido_anterior:
        objetivo = _buscar_exacto(existentes, operacion.contenido_anterior)
        if objetivo is None:
            objetivo = _buscar_lexical(existentes, operacion.contenido_anterior)
    if objetivo is None and operacion.contenido:
        objetivo = _buscar_exacto(existentes, operacion.contenido)
        if objetivo is None:
            objetivo = _buscar_por_similitud(existentes, operacion.embedding, umbral_similitud)
        if objetivo is None:
            objetivo = _buscar_lexical(existentes, operacion.contenido)
    if objetivo is None:
        return PlanRecuerdo(accion="sin_cambio")
    return PlanRecuerdo(
        accion="olvidar",
        id=objetivo.id,
        contenido=objetivo.contenido,
        critico=objetivo.critico,
        embedding=objetivo.embedding,
    )


def aplicar_plan(
    existentes: Sequence[RecuerdoDominio],
    plan: PlanRecuerdo,
    *,
    nuevo_id: uuid.UUID | None = None,
) -> list[RecuerdoDominio]:
    """Aplica un PlanRecuerdo sobre una lista pura; útil para reglas y pruebas unitarias."""
    if plan.accion == "sin_cambio":
        return list(existentes)
    if plan.accion == "olvidar":
        return [recuerdo for recuerdo in existentes if recuerdo.id != plan.id]
    if plan.accion in ("actualizar", "fusionar"):
        actualizados: list[RecuerdoDominio] = []
        for recuerdo in existentes:
            if recuerdo.id == plan.id:
                contenido = plan.contenido if plan.contenido is not None else recuerdo.contenido
                embedding = plan.embedding
                if embedding is None and normalizar_contenido(contenido) == normalizar_contenido(
                    recuerdo.contenido
                ):
                    embedding = recuerdo.embedding
                actualizados.append(
                    RecuerdoDominio(
                        id=recuerdo.id,
                        contenido=contenido,
                        embedding=embedding,
                        critico=plan.critico,
                    )
                )
            else:
                actualizados.append(recuerdo)
        return actualizados
    # crear
    if plan.contenido is None:
        return list(existentes)
    identificador = nuevo_id or uuid.uuid4()
    return [
        *existentes,
        RecuerdoDominio(
            id=identificador,
            contenido=plan.contenido,
            embedding=plan.embedding,
            critico=plan.critico,
        ),
    ]


def estimar_tokens(texto: str) -> int:
    """Estimación determinista y conservadora de tokens para presupuesto de contexto."""
    return max(1, (len(texto) + 3) // 4)


def seleccionar_por_presupuesto(contenidos: Sequence[str], max_tokens: int) -> list[int]:
    """Devuelve los índices (en orden recibido) que caben en el presupuesto de tokens."""
    if max_tokens <= 0:
        return []
    seleccionados: list[int] = []
    consumidos = 0
    for indice, contenido in enumerate(contenidos):
        costo = estimar_tokens(contenido)
        if consumidos + costo > max_tokens:
            break
        seleccionados.append(indice)
        consumidos += costo
    return seleccionados
