"""Herramientas `temporizador` y `recordatorio`: crear, listar y cancelar Avisos del Perfil."""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal, cast

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator, model_validator

from app.domain.avisos import (
    MAX_DURACION_SEGUNDOS,
    AvisoNoCancelable,
    AvisoNoEncontrado,
    FechaInvalida,
    FechaPasada,
    asegurar_utc,
    calcular_due_at_recordatorio,
    calcular_due_at_temporizador,
)
from app.logging import log_event
from app.models import Aviso
from app.tools.registro import ContextoHerramientas, Herramienta, ResultadoHerramienta


def _uuid_estricto(valor: object) -> uuid.UUID:
    if isinstance(valor, uuid.UUID):
        return valor
    if isinstance(valor, str):
        try:
            return uuid.UUID(valor.strip())
        except ValueError as exc:
            raise ValueError("El identificador no es un UUID válido") from exc
    raise ValueError("El identificador debe ser un UUID en texto")


UuidTexto = Annotated[uuid.UUID, BeforeValidator(_uuid_estricto)]


class ArgsTemporizador(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    accion: Literal["crear", "listar", "cancelar"]
    duracion_segundos: int | None = Field(default=None, gt=0, le=MAX_DURACION_SEGUNDOS)
    etiqueta: str | None = Field(default=None, max_length=200)
    aviso_id: UuidTexto | None = None

    @field_validator("etiqueta")
    @classmethod
    def _etiqueta_no_vacia(cls, value: str | None) -> str | None:
        if value is None:
            return None
        limpia = " ".join(value.split())
        if not limpia:
            raise ValueError("La etiqueta no puede estar vacía")
        return limpia

    @model_validator(mode="after")
    def _coherente(self) -> ArgsTemporizador:
        if self.accion == "crear":
            if self.duracion_segundos is None:
                raise ValueError("Para crear un Temporizador hace falta duracion_segundos")
            if self.aviso_id is not None:
                raise ValueError("Crear un Temporizador no acepta aviso_id")
        elif self.accion == "listar":
            if any(
                valor is not None
                for valor in (self.duracion_segundos, self.etiqueta, self.aviso_id)
            ):
                raise ValueError("Listar no acepta duracion_segundos, etiqueta ni aviso_id")
        else:
            if self.aviso_id is None:
                raise ValueError("Para cancelar un Temporizador hace falta aviso_id")
            if self.duracion_segundos is not None or self.etiqueta is not None:
                raise ValueError("Cancelar solo acepta aviso_id")
        return self


class ArgsRecordatorio(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    accion: Literal["crear", "listar", "cancelar"]
    texto: str | None = Field(default=None, max_length=500)
    fecha_hora: str | None = Field(default=None, max_length=64)
    en_segundos: int | None = Field(default=None, gt=0, le=MAX_DURACION_SEGUNDOS)
    en_minutos: int | None = Field(default=None, gt=0, le=MAX_DURACION_SEGUNDOS // 60)
    en_horas: int | None = Field(default=None, gt=0, le=MAX_DURACION_SEGUNDOS // 3600)
    en_dias: int | None = Field(default=None, gt=0, le=MAX_DURACION_SEGUNDOS // 86400)
    aviso_id: UuidTexto | None = None

    @field_validator("texto", "fecha_hora")
    @classmethod
    def _no_vacio(cls, value: str | None) -> str | None:
        if value is None:
            return None
        limpio = value.strip()
        if not limpio:
            raise ValueError("El texto no puede estar vacío")
        return limpio

    @model_validator(mode="after")
    def _coherente(self) -> ArgsRecordatorio:
        relativos = (
            self.en_segundos,
            self.en_minutos,
            self.en_horas,
            self.en_dias,
        )
        if self.accion == "crear":
            if self.texto is None:
                raise ValueError("Para crear un Recordatorio hace falta texto")
            if self.aviso_id is not None:
                raise ValueError("Crear un Recordatorio no acepta aviso_id")
            tiene_fecha = self.fecha_hora is not None
            tiene_relativo = any(valor is not None for valor in relativos)
            if tiene_fecha == tiene_relativo:
                raise ValueError(
                    "Para crear un Recordatorio indica fecha_hora o una duración relativa"
                )
            if tiene_relativo and sum(valor is not None for valor in relativos) != 1:
                raise ValueError("Indica una sola duración relativa")
        elif self.accion == "listar":
            if self.texto is not None or self.fecha_hora is not None or self.aviso_id is not None:
                raise ValueError("Listar no acepta texto, fecha_hora ni aviso_id")
            if any(valor is not None for valor in relativos):
                raise ValueError("Listar no acepta duraciones relativas")
        else:
            if self.aviso_id is None:
                raise ValueError("Para cancelar un Recordatorio hace falta aviso_id")
            if (
                self.texto is not None
                or self.fecha_hora is not None
                or any(valor is not None for valor in relativos)
            ):
                raise ValueError("Cancelar solo acepta aviso_id")
        return self


def _iso(momento: Any) -> str | None:
    if momento is None:
        return None
    if isinstance(momento, str):
        return momento
    return asegurar_utc(momento).isoformat()


def _aviso_a_dict(aviso: Aviso) -> dict[str, Any]:
    return {
        "id": str(aviso.id),
        "tipo": aviso.tipo,
        "texto": aviso.texto,
        "due_at": _iso(aviso.due_at),
        "estado": aviso.estado,
        "entregado_en": _iso(aviso.entregado_en),
        "creado_en": _iso(aviso.creado_en),
    }


def _texto_defecto_temporizador(contexto: ContextoHerramientas) -> str:
    return "Timer" if contexto.idioma == "en" else "Temporizador"


def _mensaje(contexto: ContextoHerramientas, es: str, en: str) -> str:
    return en if contexto.idioma == "en" else es


async def _listar_avisos(
    contexto: ContextoHerramientas, *, tipo: str, accion: str, etiqueta_es: str, etiqueta_en: str
) -> ResultadoHerramienta:
    servicio = contexto.servicio_avisos
    if servicio is None or contexto.perfil_id is None:
        return ResultadoHerramienta.fallo(
            "avisos_no_disponibles", "Los Avisos no están disponibles en esta sesión"
        )
    try:
        avisos = await servicio.listar_avisos(tipo=tipo, estado="pendiente")
    except Exception as exc:
        log_event(
            "tool_unexpected_error",
            level="warning",
            tool="avisos",
            operation="listar",
            error_type=type(exc).__name__,
        )
        return ResultadoHerramienta.fallo(
            "avisos_no_disponibles", "No se pudieron listar los Avisos"
        )
    return ResultadoHerramienta.exito(
        {
            "accion": accion,
            "tipo": tipo,
            "avisos": [_aviso_a_dict(aviso) for aviso in avisos],
            "total": len(avisos),
            "mensaje": _mensaje(
                contexto,
                f"Estos son tus {etiqueta_es} pendientes.",
                f"These are your pending {etiqueta_en}.",
            ),
        }
    )


async def _cancelar_aviso(
    contexto: ContextoHerramientas,
    aviso_id: uuid.UUID,
    *,
    etiqueta_es: str,
    etiqueta_en: str,
) -> ResultadoHerramienta:
    servicio = contexto.servicio_avisos
    if servicio is None or contexto.perfil_id is None:
        return ResultadoHerramienta.fallo(
            "avisos_no_disponibles", "Los Avisos no están disponibles en esta sesión"
        )
    try:
        aviso = await servicio.cancelar_aviso(aviso_id)
    except AvisoNoEncontrado:
        return ResultadoHerramienta.fallo(
            "aviso_no_encontrado", "No se encontró ese Aviso en el Perfil"
        )
    except AvisoNoCancelable:
        return ResultadoHerramienta.fallo(
            "aviso_no_pendiente", "El Aviso ya no está pendiente y no se puede cancelar"
        )
    except Exception as exc:
        log_event(
            "tool_unexpected_error",
            level="warning",
            tool="avisos",
            operation="cancelar",
            error_type=type(exc).__name__,
        )
        return ResultadoHerramienta.fallo("avisos_no_disponibles", "No se pudo cancelar el Aviso")
    return ResultadoHerramienta.exito(
        {
            "accion": "cancelar",
            "tipo": aviso.tipo,
            "estado": aviso.estado,
            "aviso": _aviso_a_dict(aviso),
            "mensaje": _mensaje(
                contexto,
                f"{etiqueta_es} cancelado.",
                f"{etiqueta_en} cancelled.",
            ),
        }
    )


async def _ejecutar_temporizador(
    contexto: ContextoHerramientas, argumentos: Any
) -> ResultadoHerramienta:
    args = cast(ArgsTemporizador, argumentos)
    servicio = contexto.servicio_avisos
    if servicio is None or contexto.perfil_id is None:
        return ResultadoHerramienta.fallo(
            "avisos_no_disponibles", "Los Avisos no están disponibles en esta sesión"
        )
    if args.accion == "listar":
        return await _listar_avisos(
            contexto,
            tipo="temporizador",
            accion="listar",
            etiqueta_es="Temporizadores",
            etiqueta_en="timers",
        )
    if args.accion == "cancelar":
        assert args.aviso_id is not None
        return await _cancelar_aviso(
            contexto,
            args.aviso_id,
            etiqueta_es="Temporizador",
            etiqueta_en="Timer",
        )
    assert args.duracion_segundos is not None
    try:
        due_at = calcular_due_at_temporizador(contexto.ahora(), args.duracion_segundos)
    except FechaInvalida as exc:
        return ResultadoHerramienta.fallo("duracion_invalida", str(exc))
    etiqueta = args.etiqueta or _texto_defecto_temporizador(contexto)
    try:
        aviso = await servicio.crear_aviso(tipo="temporizador", texto=etiqueta, due_at=due_at)
    except Exception as exc:
        log_event(
            "tool_unexpected_error",
            level="warning",
            tool="temporizador",
            operation="crear",
            error_type=type(exc).__name__,
        )
        return ResultadoHerramienta.fallo(
            "avisos_no_disponibles", "No se pudo crear el Temporizador"
        )
    return ResultadoHerramienta.exito(
        {
            "accion": "crear",
            "tipo": "temporizador",
            "estado": "pendiente",
            "aviso": _aviso_a_dict(aviso),
            "mensaje": _mensaje(contexto, "Temporizador creado.", "Timer set."),
        }
    )


async def _ejecutar_recordatorio(
    contexto: ContextoHerramientas, argumentos: Any
) -> ResultadoHerramienta:
    args = cast(ArgsRecordatorio, argumentos)
    servicio = contexto.servicio_avisos
    if servicio is None or contexto.perfil_id is None:
        return ResultadoHerramienta.fallo(
            "avisos_no_disponibles", "Los Avisos no están disponibles en esta sesión"
        )
    if args.accion == "listar":
        return await _listar_avisos(
            contexto,
            tipo="recordatorio",
            accion="listar",
            etiqueta_es="Recordatorios",
            etiqueta_en="reminders",
        )
    if args.accion == "cancelar":
        assert args.aviso_id is not None
        return await _cancelar_aviso(
            contexto,
            args.aviso_id,
            etiqueta_es="Recordatorio",
            etiqueta_en="Reminder",
        )
    assert args.texto is not None
    try:
        due_at = calcular_due_at_recordatorio(
            contexto.ahora(),
            contexto.zona_horaria,
            fecha_hora=args.fecha_hora,
            en_segundos=args.en_segundos,
            en_minutos=args.en_minutos,
            en_horas=args.en_horas,
            en_dias=args.en_dias,
        )
    except FechaPasada as exc:
        return ResultadoHerramienta.fallo("fecha_pasada", str(exc))
    except FechaInvalida as exc:
        return ResultadoHerramienta.fallo("fecha_invalida", str(exc))
    try:
        aviso = await servicio.crear_aviso(tipo="recordatorio", texto=args.texto, due_at=due_at)
    except Exception as exc:
        log_event(
            "tool_unexpected_error",
            level="warning",
            tool="recordatorio",
            operation="crear",
            error_type=type(exc).__name__,
        )
        return ResultadoHerramienta.fallo(
            "avisos_no_disponibles", "No se pudo crear el Recordatorio"
        )
    return ResultadoHerramienta.exito(
        {
            "accion": "crear",
            "tipo": "recordatorio",
            "estado": "pendiente",
            "aviso": _aviso_a_dict(aviso),
            "mensaje": _mensaje(contexto, "Recordatorio creado.", "Reminder set."),
        }
    )


HERRAMIENTA_TEMPORIZADOR = Herramienta(
    nombre="temporizador",
    descripcion=(
        "Gestiona Temporizadores con cuenta atrás. Parámetros: accion ('crear', 'listar' o "
        "'cancelar'); duracion_segundos (segundos positivos al crear, p. ej. 300 para 5 "
        "minutos); etiqueta (texto opcional del Temporizador); aviso_id (UUID al cancelar, "
        "obtenido de listar)."
    ),
    modelo_argumentos=ArgsTemporizador,
    ejecutar=_ejecutar_temporizador,
)

HERRAMIENTA_RECORDATORIO = Herramienta(
    nombre="recordatorio",
    descripcion=(
        "Gestiona Recordatorios para un momento futuro. Parámetros: accion ('crear', 'listar' "
        "o 'cancelar'); texto (qué hay que recordar al crear); fecha_hora (fecha y hora local "
        "ISO 8601 en la zona horaria del Usuario, p. ej. '2026-12-21T09:00') o una única "
        "duración relativa (en_segundos, en_minutos, en_horas o en_dias); aviso_id (UUID al "
        "cancelar, obtenido de listar). Rechaza fechas pasadas."
    ),
    modelo_argumentos=ArgsRecordatorio,
    ejecutar=_ejecutar_recordatorio,
)
