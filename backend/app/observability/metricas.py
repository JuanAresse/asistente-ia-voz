"""Medición por etapa y uso del Proveedor para cada Turno, sin contenido ni Clave.

El resumen que produce `MetricasTurno.resumen` está pensado para emitirse como una línea
JSON `turn_metrics` al cerrar el Turno. Las marcas `t_*` son milisegundos monótonos
transcurridos desde la recepción del audio (`t_audio_recibido` = 0.0) y las duraciones
derivadas se calculan entre etapas consecutivas:

- `stt_ms`: recepción del audio → fin de STT.
- `contexto_ms`: fin de STT → fin de contexto (recuperación de Memoria + prompt).
- `primer_delta_ms`: fin de contexto → primer delta de texto del LLM.
- `tts_ms`: inicio → fin de la primera síntesis TTS (`t_tts_inicio` → `t_tts_listo`).
- `primer_audio_ms`: recepción del audio → primer audio emitido.
- `total_ms`: recepción del audio → fin del Turno.

Nunca guarda texto de la conversación, contenido de Recuerdos, audio, vectores ni Clave.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal, Protocol, runtime_checkable

EstadoTurno = Literal["completado", "interrumpido", "fallido"]
ModoRecuperacion = Literal["vectorial", "fallback", "ninguna"]
OperacionUso = Literal["chat", "resumen", "extraccion", "embeddings", "stt", "tts"]
EtapaTurno = Literal[
    "audio_recibido",
    "stt_fin",
    "contexto_fin",
    "primer_delta_llm",
    "tts_inicio",
    "tts_listo",
    "primer_audio",
    "fin",
]


def _entero_uso(usage: object, *nombres: str) -> int | None:
    if usage is None:
        return None
    for nombre in nombres:
        valor: object = (
            usage.get(nombre) if isinstance(usage, Mapping) else getattr(usage, nombre, None)
        )
        if isinstance(valor, int) and not isinstance(valor, bool):
            return valor
    return None


@dataclass(frozen=True)
class UsoTokens:
    """Tokens que el Proveedor reporta para una llamada; lo ausente queda en `None`."""

    entrada_tokens: int | None = None
    salida_tokens: int | None = None
    total_tokens: int | None = None

    @classmethod
    def desde(cls, usage: object) -> UsoTokens | None:
        """Traduce el objeto `usage` de OpenAI (o un dict equivalente) sin inventar campos."""
        entrada = _entero_uso(usage, "prompt_tokens", "input_tokens")
        salida = _entero_uso(usage, "completion_tokens", "output_tokens")
        total = _entero_uso(usage, "total_tokens")
        if entrada is None and salida is None and total is None:
            return None
        return cls(entrada_tokens=entrada, salida_tokens=salida, total_tokens=total)

    def tiene_datos(self) -> bool:
        return any(
            valor is not None
            for valor in (self.entrada_tokens, self.salida_tokens, self.total_tokens)
        )


@runtime_checkable
class MedidorUso(Protocol):
    """Contrato mínimo para capturar uso desde los adaptadores del Proveedor."""

    def sumar_uso(self, operacion: OperacionUso, uso: UsoTokens | None = None) -> None: ...


@dataclass
class _HerramientaMedida:
    nombre: str
    call_id: str
    inicio: float
    fin: float | None = None
    ok: bool | None = None
    error: str | None = None


def _sumar_opcional(actual: int | None, valor: int | None) -> int | None:
    if valor is None:
        return actual
    return valor if actual is None else actual + valor


@dataclass
class _AcumuladoUso:
    llamadas: int = 0
    llamadas_con_uso: int = 0
    entrada_tokens: int | None = None
    salida_tokens: int | None = None
    total_tokens: int | None = None

    def sumar(self, uso: UsoTokens | None) -> None:
        self.llamadas += 1
        if uso is None or not uso.tiene_datos():
            return
        self.llamadas_con_uso += 1
        self.entrada_tokens = _sumar_opcional(self.entrada_tokens, uso.entrada_tokens)
        self.salida_tokens = _sumar_opcional(self.salida_tokens, uso.salida_tokens)
        self.total_tokens = _sumar_opcional(self.total_tokens, uso.total_tokens)

    def como_dict(self) -> dict[str, int | None]:
        return {
            "llamadas": self.llamadas,
            "llamadas_con_uso": self.llamadas_con_uso,
            "entrada_tokens": self.entrada_tokens,
            "salida_tokens": self.salida_tokens,
            "total_tokens": self.total_tokens,
        }


class MetricasTurno:
    """Marcas monótonas por etapa y uso acumulado de un Turno (nunca guarda contenido)."""

    def __init__(self, *, reloj: Callable[[], float] = time.monotonic) -> None:
        self._reloj = reloj
        self._inicio = reloj()
        self._marcas: dict[str, float] = {"audio_recibido": self._inicio}
        self._herramientas: list[_HerramientaMedida] = []
        self._pasos = 0
        self._recuerdos = 0
        self._modo_recuperacion: ModoRecuperacion = "ninguna"
        self._uso: dict[OperacionUso, _AcumuladoUso] = {}

    def marcar(self, etapa: EtapaTurno, *, momento: float | None = None) -> None:
        """Registra una marca monótona; si la etapa ya existe, conserva la primera."""
        if etapa in self._marcas:
            return
        self._marcas[etapa] = self._reloj() if momento is None else momento

    def iniciar_herramienta(self, *, call_id: str, nombre: str) -> None:
        self._herramientas.append(
            _HerramientaMedida(nombre=nombre, call_id=call_id, inicio=self._reloj())
        )

    def finalizar_herramienta(self, *, call_id: str, ok: bool, error: str | None = None) -> None:
        for herramienta in reversed(self._herramientas):
            if herramienta.call_id == call_id and herramienta.fin is None:
                herramienta.fin = self._reloj()
                herramienta.ok = ok
                herramienta.error = error
                return

    def contar_paso(self) -> None:
        """Cuenta una vuelta del bucle de Herramientas (una llamada al LLM con herramientas)."""
        self._pasos += 1

    def anotar_recuperacion(self, *, recuerdos: int, modo: ModoRecuperacion) -> None:
        self._recuerdos = recuerdos
        self._modo_recuperacion = modo

    def sumar_uso(self, operacion: OperacionUso, uso: UsoTokens | None = None) -> None:
        """Suma tokens de una llamada al Proveedor; sin uso reportado deja los campos en None."""
        acumulado = self._uso.setdefault(operacion, _AcumuladoUso())
        acumulado.sumar(uso)

    def _offset_ms(self, etapa: str) -> float | None:
        momento = self._marcas.get(etapa)
        if momento is None:
            return None
        return round((momento - self._inicio) * 1000, 3)

    def _offset_momento_ms(self, momento: float | None) -> float | None:
        if momento is None:
            return None
        return round((momento - self._inicio) * 1000, 3)

    def _duracion_ms(self, desde: str, hasta: str) -> float | None:
        inicio = self._marcas.get(desde)
        fin = self._marcas.get(hasta)
        if inicio is None or fin is None:
            return None
        return round((fin - inicio) * 1000, 3)

    def _resumen_uso(self) -> dict[str, Any]:
        por_operacion = {
            operacion: acumulado.como_dict() for operacion, acumulado in self._uso.items()
        }
        entrada: int | None = None
        salida: int | None = None
        total: int | None = None
        llamadas = 0
        llamadas_con_uso = 0
        for acumulado in self._uso.values():
            llamadas += acumulado.llamadas
            llamadas_con_uso += acumulado.llamadas_con_uso
            entrada = _sumar_opcional(entrada, acumulado.entrada_tokens)
            salida = _sumar_opcional(salida, acumulado.salida_tokens)
            total = _sumar_opcional(total, acumulado.total_tokens)
        return {
            "disponible": llamadas_con_uso > 0,
            "llamadas": llamadas,
            "llamadas_con_uso": llamadas_con_uso,
            "entrada_tokens": entrada,
            "salida_tokens": salida,
            "total_tokens": total,
            "por_operacion": por_operacion,
        }

    def resumen(self, *, estado: EstadoTurno, error_code: str | None = None) -> dict[str, Any]:
        """Devuelve los metadatos JSON del Turno, sin texto, audio ni vectores."""
        herramientas = [
            {
                "nombre": herramienta.nombre,
                "call_id": herramienta.call_id,
                "ok": herramienta.ok,
                "error": herramienta.error,
                "t_inicio": self._offset_momento_ms(herramienta.inicio),
                "t_fin": self._offset_momento_ms(herramienta.fin),
                "duracion_ms": None
                if herramienta.fin is None
                else round((herramienta.fin - herramienta.inicio) * 1000, 3),
            }
            for herramienta in self._herramientas
        ]
        return {
            "estado": estado,
            "error_code": error_code,
            "t_audio_recibido": self._offset_ms("audio_recibido"),
            "t_stt_fin": self._offset_ms("stt_fin"),
            "t_contexto_fin": self._offset_ms("contexto_fin"),
            "t_primer_delta_llm": self._offset_ms("primer_delta_llm"),
            "t_tts_inicio": self._offset_ms("tts_inicio"),
            "t_tts_listo": self._offset_ms("tts_listo"),
            "t_primer_audio": self._offset_ms("primer_audio"),
            "t_fin": self._offset_ms("fin"),
            "stt_ms": self._duracion_ms("audio_recibido", "stt_fin"),
            "contexto_ms": self._duracion_ms("stt_fin", "contexto_fin"),
            "primer_delta_ms": self._duracion_ms("contexto_fin", "primer_delta_llm"),
            "tts_ms": self._duracion_ms("tts_inicio", "tts_listo"),
            "primer_audio_ms": self._duracion_ms("audio_recibido", "primer_audio"),
            "total_ms": self._duracion_ms("audio_recibido", "fin"),
            "pasos_herramientas": self._pasos,
            "herramientas": herramientas,
            "recuerdos_inyectados": self._recuerdos,
            "modo_recuperacion": self._modo_recuperacion,
            "uso": self._resumen_uso(),
        }
