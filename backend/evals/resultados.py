"""Resultados crudos JSON de evals: agregación estadística y guardado versionado."""

from __future__ import annotations

import json
import os
import platform
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from evals.esquema import resumen_banco
from evals.estadistica import ic_wilson_redondeado, resumen_latencia

RESULTADOS_DIR = Path(__file__).resolve().parent / "resultados"
SCHEMA_RESULTADO_VERSION = 1
MODELOS_FAKE: dict[str, str] = {
    "chat": "fake-model",
    "stt": "fake-stt",
    "tts": "fake-tts",
    "embeddings": "fake-embeddings",
}


def condiciones_entorno(
    database_url: str,
    *,
    modo: str = "fake",
    upstream_base_url: str | None = None,
) -> dict[str, Any]:
    """Condiciones de máquina, sistema operativo y base de datos (sin credenciales)."""
    partes = urlsplit(database_url)
    condiciones: dict[str, Any] = {
        "plataforma": sys.platform,
        "sistema_operativo": platform.platform(),
        "cpu": platform.processor() or platform.machine(),
        "nucleos": os.cpu_count(),
        "python": platform.python_version(),
        "entorno": "local",
        "base_datos": {
            "motor": "PostgreSQL con pgvector",
            "driver": partes.scheme,
            "host": partes.hostname,
            "puerto": partes.port,
            "base": partes.path.lstrip("/") or None,
        },
        "nota_tiempos": (
            "Tiempos de turn_metrics medidos por el backend real en TestClient contra "
            "PostgreSQL y Proveedor falso locales; incluyen el overhead del arnés y no "
            "representan red externa ni un modelo real."
        ),
    }
    if modo == "opencode-go":
        condiciones["nota_tiempos"] = (
            "Tiempos de turn_metrics medidos por el backend real en TestClient contra "
            "PostgreSQL local y el Proveedor puente: chat y embeddings reales contra "
            "OpenCode Go (incluyen red y modelo); STT y TTS simulados localmente de forma "
            "determinista; incluyen el overhead del arnés y del puente."
        )
        condiciones["red"] = {
            "proveedor": "OpenCode Go",
            "upstream_base_url": upstream_base_url,
            "chat_embeddings": "reales (red + modelo)",
            "audio": "STT/TTS falsos deterministas locales",
        }
    return condiciones


def _sumar_opcional(actual: int | None, valor: object) -> int | None:
    if isinstance(valor, int) and not isinstance(valor, bool):
        return valor if actual is None else actual + valor
    return actual


def _tokens_de_casos(casos: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    entrada: int | None = None
    salida: int | None = None
    total: int | None = None
    disponible = False
    hay_tokens_de_caso = any(isinstance(caso.get("tokens"), Mapping) for caso in casos)
    for caso in casos:
        if hay_tokens_de_caso:
            uso = caso.get("tokens")
        else:
            turn_metrics = caso.get("turn_metrics")
            if not isinstance(turn_metrics, Mapping):
                continue
            uso = turn_metrics.get("uso")
        if not isinstance(uso, Mapping):
            continue
        if uso.get("disponible") is True:
            disponible = True
        entrada = _sumar_opcional(entrada, uso.get("entrada_tokens", uso.get("entrada")))
        salida = _sumar_opcional(salida, uso.get("salida_tokens", uso.get("salida")))
        total = _sumar_opcional(total, uso.get("total_tokens", uso.get("total")))
    if not disponible:
        return {"entrada": None, "salida": None, "total": None, "disponible": False}
    return {"entrada": entrada, "salida": salida, "total": total, "disponible": True}


def _costo_de_casos(casos: Sequence[Mapping[str, Any]]) -> float | None:
    if not casos:
        return None
    if not any("costo_usd" in caso for caso in casos):
        return None
    costos = [caso.get("costo_usd") for caso in casos]
    if not all(isinstance(costo, int | float) and not isinstance(costo, bool) for costo in costos):
        return None
    return round(sum(float(costo) for costo in costos if isinstance(costo, int | float)), 8)


def resumen_de_casos(casos: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Agregados de un conjunto de casos: exactitud con Wilson, latencias, pasos, uso."""
    n = len(casos)
    aciertos = sum(1 for caso in casos if caso.get("passed") is True)
    errores_ejecucion = sum(1 for caso in casos if caso.get("estado") == "error")
    latencias: list[float] = []
    for caso in casos:
        latencia = caso.get("latencia_ms")
        if isinstance(latencia, int | float) and not isinstance(latencia, bool):
            latencias.append(float(latencia))
    pasos = [
        caso["pasos"]
        for caso in casos
        if isinstance(caso.get("pasos"), int) and not isinstance(caso.get("pasos"), bool)
    ]
    return {
        "n": n,
        "aciertos": aciertos,
        "exactitud": round(aciertos / n, 4) if n else 0.0,
        "ic95_wilson": ic_wilson_redondeado(aciertos, n),
        "latencia_ms": resumen_latencia(latencias),
        "pasos_medios": round(sum(pasos) / len(pasos), 2) if pasos else None,
        "tokens": _tokens_de_casos(casos),
        "costo_usd": _costo_de_casos(casos),
        "tasa_error": round(errores_ejecucion / n, 4) if n else 0.0,
        "errores": errores_ejecucion,
    }


def resumen_de_casos_memoria(casos: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Agregados de un banco de Memoria: exactitud, IC de Wilson, inyección y tasa de error."""
    n = len(casos)
    aciertos = sum(1 for caso in casos if caso.get("passed") is True)
    errores_ejecucion = sum(1 for caso in casos if caso.get("estado") == "error")
    contextos: list[float] = []
    for caso in casos:
        pasos = caso.get("pasos")
        if not isinstance(pasos, Sequence) or isinstance(pasos, str):
            continue
        for paso in pasos:
            if not isinstance(paso, Mapping):
                continue
            turn_metrics = paso.get("turn_metrics")
            if not isinstance(turn_metrics, Mapping):
                continue
            contexto = turn_metrics.get("contexto_ms")
            if isinstance(contexto, int | float) and not isinstance(contexto, bool):
                contextos.append(float(contexto))
    return {
        "n": n,
        "aciertos": aciertos,
        "exactitud": round(aciertos / n, 4) if n else 0.0,
        "ic95_wilson": ic_wilson_redondeado(aciertos, n),
        "latencia_inyeccion_ms": resumen_latencia(contextos),
        "tokens": _tokens_de_casos(casos),
        "costo_usd": _costo_de_casos(casos),
        "tasa_error": round(errores_ejecucion / n, 4) if n else 0.0,
        "errores": errores_ejecucion,
    }


def construir_resultado_memoria(
    *,
    banco: Mapping[str, Any],
    modo: str,
    semilla: int,
    repeticiones: int,
    max_casos: int | None,
    casos: Sequence[Mapping[str, Any]],
    fecha: str,
    commit: str,
    proveedor: str = "fake",
    modelos: Mapping[str, str] | None = None,
    presupuesto_max_usd: float | None = None,
    uso_proveedor: Mapping[str, Any] | None = None,
    configuracion_extra: Mapping[str, Any] | None = None,
    condiciones: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Arma el resultado crudo del banco ``memoria`` con contadores y latencia de inyección."""
    por_categoria: dict[str, Any] = {}
    categorias = sorted({str(caso.get("categoria", "")) for caso in casos})
    for categoria in categorias:
        de_categoria = [caso for caso in casos if str(caso.get("categoria", "")) == categoria]
        por_categoria[categoria] = resumen_de_casos_memoria(de_categoria)
    resumen = resumen_de_casos_memoria(casos)
    contaminacion = sum(
        int(caso.get("contaminacion_perfiles", 0))
        for caso in casos
        if isinstance(caso.get("contaminacion_perfiles"), int)
    )
    duplicados = sum(
        int(caso.get("duplicados_residuales", 0))
        for caso in casos
        if isinstance(caso.get("duplicados_residuales"), int)
    )
    configuracion: dict[str, Any] = {
        "semilla": semilla,
        "repeticiones": repeticiones,
        "max_casos": max_casos,
        "presupuesto_max_usd": presupuesto_max_usd,
    }
    if configuracion_extra:
        configuracion.update(configuracion_extra)
    resultado: dict[str, Any] = {
        "schema_version": SCHEMA_RESULTADO_VERSION,
        "fecha": fecha,
        "commit": commit,
        "modo": modo,
        "proveedor": proveedor,
        "modelos": dict(modelos or MODELOS_FAKE),
        "banco": resumen_banco(banco),
        "condiciones": dict(condiciones) if condiciones is not None else {},
        "configuracion": configuracion,
        "resumen": resumen,
        "por_categoria": por_categoria,
        "contaminacion_perfiles": contaminacion,
        "duplicados_residuales": duplicados,
        "latencia_inyeccion_ms": resumen["latencia_inyeccion_ms"],
        "casos": [dict(caso) for caso in casos],
    }
    if uso_proveedor is not None:
        resultado["uso_proveedor"] = dict(uso_proveedor)
    return resultado


def construir_resultado(
    *,
    banco: Mapping[str, Any],
    modo: str,
    semilla: int,
    repeticiones: int,
    max_casos: int | None,
    casos: Sequence[Mapping[str, Any]],
    fecha: str,
    commit: str,
    proveedor: str = "fake",
    modelos: Mapping[str, str] | None = None,
    presupuesto_max_usd: float | None = None,
    uso_proveedor: Mapping[str, Any] | None = None,
    configuracion_extra: Mapping[str, Any] | None = None,
    condiciones: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Arma el resultado crudo versionado con resumen global, por categoría y por caso."""
    por_categoria: dict[str, Any] = {}
    categorias = sorted({str(caso.get("categoria", "")) for caso in casos})
    for categoria in categorias:
        de_categoria = [caso for caso in casos if str(caso.get("categoria", "")) == categoria]
        por_categoria[categoria] = resumen_de_casos(de_categoria)
    configuracion: dict[str, Any] = {
        "semilla": semilla,
        "repeticiones": repeticiones,
        "max_casos": max_casos,
        "presupuesto_max_usd": presupuesto_max_usd,
    }
    if configuracion_extra:
        configuracion.update(configuracion_extra)
    resultado: dict[str, Any] = {
        "schema_version": SCHEMA_RESULTADO_VERSION,
        "fecha": fecha,
        "commit": commit,
        "modo": modo,
        "proveedor": proveedor,
        "modelos": dict(modelos or MODELOS_FAKE),
        "banco": resumen_banco(banco),
        "condiciones": dict(condiciones) if condiciones is not None else {},
        "configuracion": configuracion,
        "resumen": resumen_de_casos(casos),
        "por_categoria": por_categoria,
        "casos": [dict(caso) for caso in casos],
    }
    if uso_proveedor is not None:
        resultado["uso_proveedor"] = dict(uso_proveedor)
    return resultado


def nombre_resultado(banco_id: str, modo: str, *, momento: datetime | None = None) -> str:
    """Nombre estable ``<YYYYMMDD-HHMMSS>-<banco>-<modo>.json`` en hora UTC."""
    instante = (momento or datetime.now(UTC)).astimezone(UTC)
    return f"{instante.strftime('%Y%m%d-%H%M%S')}-{banco_id}-{modo}.json"


def _destino_libre(directorio: Path, base: str) -> Path:
    destino = directorio / base
    contador = 2
    while destino.exists():
        destino = directorio / f"{base.removesuffix('.json')}-{contador}.json"
        contador += 1
    return destino


def guardar_resultado(
    resultado: Mapping[str, Any],
    *,
    ruta: Path | None = None,
    resultados_dir: Path | None = None,
    momento: datetime | None = None,
) -> Path:
    """Escribe el resultado crudo JSON; devuelve la ruta final.

    Sin ``ruta`` (o si ``ruta`` es un directorio existente) usa
    ``resultados_dir/<YYYYMMDD-HHMMSS>-<banco>-<modo>.json`` y agrega ``-2``, ``-3``…
    si el nombre ya existe. Con una ruta de archivo explícita escribe en esa ruta.
    """
    banco = resultado.get("banco")
    banco_id = str(banco.get("id", "banco")) if isinstance(banco, Mapping) else "banco"
    modo = str(resultado.get("modo", "fake"))
    if ruta is None:
        directorio = resultados_dir or RESULTADOS_DIR
        directorio.mkdir(parents=True, exist_ok=True)
        destino = _destino_libre(directorio, nombre_resultado(banco_id, modo, momento=momento))
    elif ruta.exists() and ruta.is_dir():
        ruta.mkdir(parents=True, exist_ok=True)
        destino = _destino_libre(ruta, nombre_resultado(banco_id, modo, momento=momento))
    else:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        destino = ruta
    with destino.open("w", encoding="utf-8", newline="\n") as archivo:
        archivo.write(json.dumps(resultado, ensure_ascii=False, indent=2) + "\n")
    return destino
