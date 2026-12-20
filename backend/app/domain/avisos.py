"""Reglas puras de Avisos: cálculo de `due_at`, rechazo de fechas pasadas y anuncio hablado."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, tzinfo
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

TipoAviso = Literal["temporizador", "recordatorio"]
EstadoAviso = Literal["pendiente", "entregado", "cancelado"]

TIPOS_AVISO: tuple[str, ...] = ("temporizador", "recordatorio")
ESTADOS_AVISO: tuple[str, ...] = ("pendiente", "entregado", "cancelado")
MAX_DURACION_SEGUNDOS = 30 * 24 * 60 * 60


class AvisoNoEncontrado(Exception):
    """El Aviso solicitado no existe en el Perfil."""


class AvisoNoCancelable(Exception):
    """El Aviso ya no está pendiente y no se puede cancelar."""


class FechaInvalida(Exception):
    """La fecha, duración o combinación de parámetros no es válida."""


class FechaPasada(Exception):
    """La fecha calculada ya ha pasado."""


def limpiar_texto(texto: str) -> str:
    """Normaliza espacios visibles de un texto de Aviso."""
    return " ".join(texto.split())


def asegurar_utc(momento: datetime) -> datetime:
    """Devuelve el momento en UTC; si es ingenuo se interpreta como UTC."""
    if momento.tzinfo is None:
        return momento.replace(tzinfo=UTC)
    return momento.astimezone(UTC)


def resolver_zona(zona_horaria: str) -> tzinfo:
    """Zona IANA del Usuario; si no es válida se cae a UTC."""
    try:
        return ZoneInfo(zona_horaria)
    except (ZoneInfoNotFoundError, ValueError):
        return UTC


def parsear_fecha_hora_local(texto: str, zona_horaria: str) -> datetime:
    """Interpreta una fecha/hora ISO 8601 local en la zona del Usuario y la devuelve en UTC."""
    limpio = texto.strip()
    if not limpio:
        raise FechaInvalida("La fecha y hora no puede estar vacía")
    try:
        momento = datetime.fromisoformat(limpio)
    except ValueError as exc:
        raise FechaInvalida(
            "La fecha y hora debe tener formato ISO 8601 (por ejemplo 2026-12-21T09:00)"
        ) from exc
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=resolver_zona(zona_horaria))
    return momento.astimezone(UTC)


def asegurar_fecha_futura(due_at: datetime, ahora: datetime) -> datetime:
    """Normaliza `due_at` a UTC y rechaza fechas iguales o anteriores a `ahora`."""
    momento_due = asegurar_utc(due_at)
    momento_ahora = asegurar_utc(ahora)
    if momento_due <= momento_ahora:
        raise FechaPasada("La fecha indicada ya ha pasado; elige un momento futuro")
    return momento_due


def calcular_due_at_temporizador(ahora: datetime, duracion_segundos: int) -> datetime:
    """Calcula el vencimiento de un Temporizador a partir de la duración en segundos."""
    if isinstance(duracion_segundos, bool) or duracion_segundos <= 0:
        raise FechaInvalida("La duración del Temporizador debe ser mayor que cero")
    if duracion_segundos > MAX_DURACION_SEGUNDOS:
        raise FechaInvalida("La duración del Temporizador es demasiado larga")
    return asegurar_utc(ahora) + timedelta(seconds=duracion_segundos)


def calcular_due_at_recordatorio(
    ahora: datetime,
    zona_horaria: str,
    *,
    fecha_hora: str | None = None,
    en_segundos: int | None = None,
    en_minutos: int | None = None,
    en_horas: int | None = None,
    en_dias: int | None = None,
) -> datetime:
    """Calcula el vencimiento de un Recordatorio absoluto (hora local) o relativo (offset)."""
    relativos = [
        valor for valor in (en_segundos, en_minutos, en_horas, en_dias) if valor is not None
    ]
    if fecha_hora is not None and relativos:
        raise FechaInvalida("Indica una fecha/hora o una duración relativa, no ambas")
    momento_actual = asegurar_utc(ahora)
    if fecha_hora is not None:
        momento_due = parsear_fecha_hora_local(fecha_hora, zona_horaria)
        return asegurar_fecha_futura(momento_due, momento_actual)
    if len(relativos) != 1:
        raise FechaInvalida(
            "Indica una fecha_hora o exactamente una duración relativa "
            "(en_segundos, en_minutos, en_horas o en_dias)"
        )
    valores = [en_segundos, en_minutos, en_horas, en_dias]
    cantidad: int | None = None
    for valor in valores:
        if valor is None:
            continue
        if isinstance(valor, bool) or valor <= 0:
            raise FechaInvalida("La duración relativa debe ser mayor que cero")
        cantidad = valor
        break
    assert cantidad is not None
    if en_segundos is not None:
        delta = timedelta(seconds=cantidad)
    elif en_minutos is not None:
        delta = timedelta(minutes=cantidad)
    elif en_horas is not None:
        delta = timedelta(hours=cantidad)
    else:
        delta = timedelta(days=cantidad)
    if delta.total_seconds() > MAX_DURACION_SEGUNDOS:
        raise FechaInvalida("La duración del Recordatorio es demasiado larga")
    return momento_actual + delta


def formatear_anuncio_aviso(tipo: str, texto: str, idioma: str) -> str:
    """Construye el texto que Vox anuncia en voz alta según el idioma de conversación."""
    limpio = limpiar_texto(texto)
    if idioma == "en":
        prefijo = "Reminder" if tipo == "recordatorio" else "Timer"
    else:
        prefijo = "Recordatorio" if tipo == "recordatorio" else "Temporizador"
    if not limpio or limpio.casefold() == prefijo.casefold():
        return prefijo
    return f"{prefijo}: {limpio}"
