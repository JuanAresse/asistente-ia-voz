"""Registro de Herramientas: esquemas JSON, validación estricta y ejecución aislada."""

from __future__ import annotations

import json
import uuid
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, tzinfo
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

if TYPE_CHECKING:
    from app.observability.metricas import MetricasTurno
    from app.providers.runtime import ProveedorResuelto
    from app.services.avisos import ServicioAvisos
    from app.services.memoria import ServicioRecuerdos
    from app.services.notas_listas import ServicioNotasListas

from pydantic import BaseModel, ValidationError

from app.logging import log_event


@dataclass(frozen=True)
class ErrorHerramienta:
    """Fallo estructurado de una Herramienta, devuelto al modelo sin romper el Turno."""

    code: str
    message: str


@dataclass
class ResultadoHerramienta:
    """Resultado de ejecutar una Herramienta."""

    ok: bool
    datos: dict[str, Any] = field(default_factory=dict)
    error: ErrorHerramienta | None = None
    accion_navegador: str | None = None
    fuentes: list[dict[str, str]] = field(default_factory=list)

    @classmethod
    def exito(
        cls,
        datos: dict[str, Any],
        *,
        accion_navegador: str | None = None,
        fuentes: list[dict[str, str]] | None = None,
    ) -> ResultadoHerramienta:
        return cls(
            ok=True,
            datos=datos,
            accion_navegador=accion_navegador,
            fuentes=list(fuentes or []),
        )

    @classmethod
    def fallo(cls, code: str, message: str) -> ResultadoHerramienta:
        return cls(ok=False, error=ErrorHerramienta(code=code, message=message))

    def para_modelo(self) -> dict[str, Any]:
        if self.ok:
            return {"ok": True, "resultado": self.datos}
        error = self.error or ErrorHerramienta(
            code="error_interno", message="La Herramienta falló de forma inesperada"
        )
        return {"ok": False, "error": {"code": error.code, "message": error.message}}


@dataclass
class ContextoHerramientas:
    """Contexto de ejecución de las Herramientas de una conexión de Conversación."""

    zona_horaria: str
    idioma: str = "es"
    perfil_id: uuid.UUID | None = None
    reloj: Callable[[], datetime] | None = None
    turno_id: uuid.UUID | None = None
    proveedor: ProveedorResuelto | None = None
    servicio_recuerdos: ServicioRecuerdos | None = None
    servicio_notas_listas: ServicioNotasListas | None = None
    servicio_avisos: ServicioAvisos | None = None
    metricas: MetricasTurno | None = None

    def ahora(self) -> datetime:
        momento = self.reloj() if self.reloj is not None else datetime.now(UTC)
        if momento.tzinfo is None:
            return momento.replace(tzinfo=UTC)
        return momento

    def zona(self) -> tzinfo:
        try:
            return ZoneInfo(self.zona_horaria)
        except (ZoneInfoNotFoundError, ValueError):
            return UTC


EjecutarHerramienta = Callable[[ContextoHerramientas, Any], Awaitable[ResultadoHerramienta]]


@dataclass(frozen=True)
class Herramienta:
    """Definición de una Herramienta con su esquema JSON y su ejecutor."""

    nombre: str
    descripcion: str
    modelo_argumentos: type[BaseModel]
    ejecutar: EjecutarHerramienta

    def esquema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.nombre,
                "description": self.descripcion,
                "parameters": self.modelo_argumentos.model_json_schema(),
            },
        }


def _mensaje_validacion(exc: ValidationError) -> str:
    partes: list[str] = []
    for error in exc.errors():
        ubicacion = ".".join(str(pieza) for pieza in error.get("loc", ())) or "argumentos"
        partes.append(f"{ubicacion}: {error.get('msg', 'valor no válido')}")
    return "; ".join(partes)[:300]


class RegistroHerramientas:
    """Catálogo de Herramientas con validación estricta de argumentos."""

    def __init__(self, herramientas: Iterable[Herramienta]) -> None:
        self._por_nombre: dict[str, Herramienta] = {}
        for herramienta in herramientas:
            if herramienta.nombre in self._por_nombre:
                raise ValueError(f"Herramienta duplicada: {herramienta.nombre}")
            self._por_nombre[herramienta.nombre] = herramienta

    @property
    def nombres(self) -> list[str]:
        return list(self._por_nombre)

    def definiciones(self) -> list[dict[str, Any]]:
        """Esquemas JSON en el formato de `tools` de la API de chat."""
        return [herramienta.esquema() for herramienta in self._por_nombre.values()]

    async def ejecutar(
        self,
        nombre: str,
        argumentos: str | dict[str, Any],
        contexto: ContextoHerramientas,
    ) -> ResultadoHerramienta:
        herramienta = self._por_nombre.get(nombre)
        if herramienta is None:
            return ResultadoHerramienta.fallo(
                "herramienta_desconocida", f"La Herramienta '{nombre}' no existe"
            )
        if isinstance(argumentos, str):
            texto = argumentos.strip()
            if not texto:
                bruto: Any = {}
            else:
                try:
                    bruto = json.loads(texto)
                except json.JSONDecodeError:
                    return ResultadoHerramienta.fallo(
                        "argumentos_invalidos", "Los argumentos no son JSON válido"
                    )
        else:
            bruto = argumentos
        if not isinstance(bruto, dict):
            return ResultadoHerramienta.fallo(
                "argumentos_invalidos", "Los argumentos deben ser un objeto JSON"
            )
        try:
            validos = herramienta.modelo_argumentos.model_validate(bruto)
        except ValidationError as exc:
            return ResultadoHerramienta.fallo("argumentos_invalidos", _mensaje_validacion(exc))
        try:
            return await herramienta.ejecutar(contexto, validos)
        except Exception as exc:
            log_event(
                "tool_unexpected_error",
                level="error",
                tool=nombre,
                error_type=type(exc).__name__,
            )
            return ResultadoHerramienta.fallo(
                "error_interno", "La Herramienta falló de forma inesperada"
            )
