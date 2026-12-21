"""Estadística pura para las evals de voz: IC de Wilson y percentiles nearest-rank.

Métodos documentados en el ADR 0008:

- Proporciones (exactitud): intervalo de confianza de Wilson al 95 % con
  ``z = 1.959963984540054``. Se redondea a 4 decimales al publicarlo en JSON.
- Latencias: percentil nearest-rank: ``rango = ceil(p / 100 * n)`` (mínimo 1) y se toma
  el elemento en ``rango - 1`` de los datos ordenados. Con ``n = 0`` devuelve ``None``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TypedDict

Z_95 = 1.959963984540054
DECIMALES_IC = 4
DECIMALES_LATENCIA = 2


class ResumenLatencia(TypedDict):
    p50: float | None
    p95: float | None


def intervalo_wilson(aciertos: int, n: int, *, z: float = Z_95) -> tuple[float, float]:
    """Devuelve el intervalo de confianza de Wilson para ``aciertos`` de ``n`` ensayos.

    Con ``n == 0`` devuelve ``(0.0, 1.0)`` (sin información, no se inventa precisión).
    """
    if n < 0 or aciertos < 0 or aciertos > n:
        raise ValueError("aciertos y n deben cumplir 0 <= aciertos <= n")
    if n == 0:
        return (0.0, 1.0)
    proporcion = aciertos / n
    z_cuadrado = z * z
    denominador = 1.0 + z_cuadrado / n
    centro = (proporcion + z_cuadrado / (2.0 * n)) / denominador
    margen = (z / denominador) * math.sqrt(
        proporcion * (1.0 - proporcion) / n + z_cuadrado / (4.0 * n * n)
    )
    return (max(0.0, centro - margen), min(1.0, centro + margen))


def ic_wilson_redondeado(aciertos: int, n: int) -> list[float]:
    """IC 95 % de Wilson listo para el JSON de resultados (4 decimales)."""
    limite_inferior, limite_superior = intervalo_wilson(aciertos, n)
    return [round(limite_inferior, DECIMALES_IC), round(limite_superior, DECIMALES_IC)]


def percentil(valores: Sequence[float], p: float) -> float | None:
    """Percentil nearest-rank: ``rango = ceil(p/100 * n)`` y elemento ``rango - 1``."""
    if not 0.0 < p <= 100.0:
        raise ValueError("p debe estar en (0, 100]")
    if not valores:
        return None
    ordenados = sorted(valores)
    rango = math.ceil(p / 100.0 * len(ordenados))
    indice = min(max(rango, 1), len(ordenados)) - 1
    return float(ordenados[indice])


def resumen_latencia(valores: Sequence[float]) -> ResumenLatencia:
    """p50 y p95 nearest-rank redondeados a 2 decimales (``None`` si no hay datos)."""
    p50 = percentil(valores, 50.0)
    p95 = percentil(valores, 95.0)
    return {
        "p50": None if p50 is None else round(p50, DECIMALES_LATENCIA),
        "p95": None if p95 is None else round(p95, DECIMALES_LATENCIA),
    }
