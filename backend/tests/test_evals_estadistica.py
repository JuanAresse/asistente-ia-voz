"""Pruebas de la estadística pura de evals: Wilson y percentil nearest-rank."""

from __future__ import annotations

import pytest

from evals.estadistica import (
    ic_wilson_redondeado,
    intervalo_wilson,
    percentil,
    resumen_latencia,
)


@pytest.mark.parametrize(
    ("aciertos", "n", "lo", "hi"),
    [
        # Referencias conocidas de Wilson 95 % (z = 1.959963984540054), 4 decimales.
        (5, 10, 0.2366, 0.7634),
        (50, 100, 0.4038, 0.5962),
        (0, 10, 0.0, 0.2775),
        (3, 3, 0.4385, 1.0),
        (0, 3, 0.0, 0.5615),
        (1, 1, 0.2065, 1.0),
        (2, 3, 0.2077, 0.9385),
    ],
)
def test_intervalo_wilson_con_valores_conocidos(
    aciertos: int, n: int, lo: float, hi: float
) -> None:
    obtenido_lo, obtenido_hi = intervalo_wilson(aciertos, n)
    assert obtenido_lo == pytest.approx(lo, abs=1e-4)
    assert obtenido_hi == pytest.approx(hi, abs=1e-4)


def test_intervalo_wilson_con_n_cero_no_inventa_precision() -> None:
    assert intervalo_wilson(0, 0) == (0.0, 1.0)
    assert ic_wilson_redondeado(0, 0) == [0.0, 1.0]


def test_intervalo_wilson_redondeado_a_cuatro_decimales() -> None:
    assert ic_wilson_redondeado(3, 3) == [0.4385, 1.0]
    assert ic_wilson_redondeado(0, 3) == [0.0, 0.5615]


def test_intervalo_wilson_rechaza_conteos_incoherentes() -> None:
    with pytest.raises(ValueError):
        intervalo_wilson(4, 3)
    with pytest.raises(ValueError):
        intervalo_wilson(-1, 3)
    with pytest.raises(ValueError):
        intervalo_wilson(0, -1)


def test_percentil_nearest_rank_con_valores_conocidos() -> None:
    datos = [10.0, 20.0, 30.0, 40.0, 50.0]
    assert percentil(datos, 50.0) == 30.0
    assert percentil(datos, 95.0) == 50.0
    assert percentil(datos, 100.0) == 50.0
    assert percentil(datos, 20.0) == 10.0
    # nearest-rank con n par: rango = ceil(p/100 * n)
    assert percentil([1.0, 2.0, 3.0, 4.0], 50.0) == 2.0
    assert percentil([1.0, 2.0, 3.0, 4.0], 95.0) == 4.0
    assert percentil([1.0, 2.0, 3.0, 4.0], 25.0) == 1.0
    assert percentil([5.0, 7.0], 50.0) == 5.0
    assert percentil([40.0, 10.0, 30.0, 20.0], 50.0) == 20.0


def test_percentil_vacio_devuelve_none() -> None:
    assert percentil([], 50.0) is None
    assert percentil([], 95.0) is None


def test_percentil_rechaza_porcentaje_fuera_de_rango() -> None:
    with pytest.raises(ValueError):
        percentil([1.0], 0.0)
    with pytest.raises(ValueError):
        percentil([1.0], 101.0)


def test_resumen_latencia_redondea_a_dos_decimales() -> None:
    assert resumen_latencia([12.345, 20.0, 30.678]) == {"p50": 20.0, "p95": 30.68}
    assert resumen_latencia([]) == {"p50": None, "p95": None}
