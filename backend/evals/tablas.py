"""Generador de tablas Markdown desde los resultados crudos JSON de evals."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

_ETIQUETAS_MODO = {
    "fake": "fake (determinista)",
    "opencode-go": "opencode-go (real: chat+embeddings; audio falso)",
}
_ENCABEZADO_RESUMEN = (
    "| Modo | Banco | N | Aciertos | Exactitud (IC 95 %) | p50 (ms) | p95 (ms) "
    "| Pasos | Tokens (ent/sal) | Costo (USD) | Tasa de error |"
)
_SEPARADOR_RESUMEN = "|---|---|---|---|---|---|---|---|---|---|---|"
_ENCABEZADO_CATEGORIAS = (
    "| Categoría | N | Aciertos | Exactitud (IC 95 %) | p50 (ms) | p95 (ms) | Pasos | Costo (USD) |"
)
_SEPARADOR_CATEGORIAS = "|---|---|---|---|---|---|---|---|"
_ENCABEZADO_RESUMEN_MEMORIA = (
    "| Modo | Banco | N | Aciertos | Exactitud (IC 95 %) | Inyección p50 (ms) "
    "| Inyección p95 (ms) | Contaminación | Duplicados residuales | Tokens (ent/sal) "
    "| Costo (USD) | Tasa de error |"
)
_SEPARADOR_RESUMEN_MEMORIA = "|---|---|---|---|---|---|---|---|---|---|---|---|"
_ENCABEZADO_CATEGORIAS_MEMORIA = (
    "| Categoría | N | Aciertos | Exactitud (IC 95 %) | Inyección p50 (ms) "
    "| Inyección p95 (ms) | Tokens (ent/sal) | Costo (USD) | Tasa de error |"
)
_SEPARADOR_CATEGORIAS_MEMORIA = "|---|---|---|---|---|---|---|---|---|"


def _etiqueta_modo(modo: object) -> str:
    texto = str(modo)
    return _ETIQUETAS_MODO.get(texto, texto)


def _numero_porcentaje(valor: object) -> str | None:
    if isinstance(valor, int | float) and not isinstance(valor, bool):
        porcentaje = (Decimal(str(valor)) * Decimal(100)).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
        return f"{porcentaje}"
    return None


def _porcentaje(valor: object) -> str:
    numero = _numero_porcentaje(valor)
    return "—" if numero is None else f"{numero} %"


def _exactitud_con_ic(stats: Mapping[str, Any]) -> str:
    exactitud = _porcentaje(stats.get("exactitud"))
    ic = stats.get("ic95_wilson")
    if isinstance(ic, list) and len(ic) == 2:
        limite_inferior = _numero_porcentaje(ic[0])
        limite_superior = _numero_porcentaje(ic[1])
        if limite_inferior is not None and limite_superior is not None:
            return f"{exactitud} [{limite_inferior}, {limite_superior}]"
    return exactitud


def _latencia(latencia: object, campo: str) -> str:
    if isinstance(latencia, Mapping):
        valor = latencia.get(campo)
        if isinstance(valor, int | float) and not isinstance(valor, bool):
            return f"{float(valor):.1f}"
    return "—"


def _pasos(stats: Mapping[str, Any]) -> str:
    valor = stats.get("pasos_medios")
    if isinstance(valor, int | float) and not isinstance(valor, bool):
        return f"{float(valor):.2f}"
    return "—"


def _tokens(stats: Mapping[str, Any]) -> str:
    tokens = stats.get("tokens")
    if not isinstance(tokens, Mapping) or tokens.get("disponible") is not True:
        return "no disponible"
    entrada = tokens.get("entrada")
    salida = tokens.get("salida")
    if isinstance(entrada, int | float) and isinstance(salida, int | float):
        return f"{entrada}/{salida}"
    return "no disponible"


def _costo(stats: Mapping[str, Any]) -> str:
    valor = stats.get("costo_usd")
    if isinstance(valor, int | float) and not isinstance(valor, bool):
        if valor != 0 and abs(float(valor)) < 0.0001:
            return f"{float(valor):.6f}"
        return f"{float(valor):.4f}"
    return "no disponible"


def _fila_resumen(resultado: Mapping[str, Any]) -> str:
    resumen = resultado.get("resumen")
    stats: Mapping[str, Any] = resumen if isinstance(resumen, Mapping) else {}
    banco = resultado.get("banco")
    datos_banco: Mapping[str, Any] = banco if isinstance(banco, Mapping) else {}
    n = stats.get("n", 0)
    aciertos = stats.get("aciertos", 0)
    celdas = [
        _etiqueta_modo(resultado.get("modo", "")),
        f"{datos_banco.get('id', '')} v{datos_banco.get('version', '')}",
        str(n),
        f"{aciertos}/{n}",
        _exactitud_con_ic(stats),
        _latencia(stats.get("latencia_ms"), "p50"),
        _latencia(stats.get("latencia_ms"), "p95"),
        _pasos(stats),
        _tokens(stats),
        _costo(stats),
        _porcentaje(stats.get("tasa_error")),
    ]
    return "| " + " | ".join(celdas) + " |"


def tabla_resumen(resultado: Mapping[str, Any]) -> str:
    """Tabla Markdown con la fila global del resultado crudo."""
    return "\n".join([_ENCABEZADO_RESUMEN, _SEPARADOR_RESUMEN, _fila_resumen(resultado)])


def tabla_consolidada(resultados: Sequence[Mapping[str, Any]]) -> str:
    """Tabla Markdown con una fila por resultado crudo (modo, banco, N, IC, latencias...)."""
    filas = [_fila_resumen(resultado) for resultado in resultados]
    return "\n".join([_ENCABEZADO_RESUMEN, _SEPARADOR_RESUMEN, *filas])


def tabla_categorias(resultado: Mapping[str, Any]) -> str:
    """Tabla Markdown por categoría del resultado crudo."""
    por_categoria = resultado.get("por_categoria")
    categorias: Mapping[str, Any] = por_categoria if isinstance(por_categoria, Mapping) else {}
    lineas = [_ENCABEZADO_CATEGORIAS, _SEPARADOR_CATEGORIAS]
    for categoria in sorted(categorias):
        stats_brutas = categorias[categoria]
        stats: Mapping[str, Any] = stats_brutas if isinstance(stats_brutas, Mapping) else {}
        n = stats.get("n", 0)
        aciertos = stats.get("aciertos", 0)
        celdas = [
            str(categoria),
            str(n),
            f"{aciertos}/{n}",
            _exactitud_con_ic(stats),
            _latencia(stats.get("latencia_ms"), "p50"),
            _latencia(stats.get("latencia_ms"), "p95"),
            _pasos(stats),
            _costo(stats),
        ]
        lineas.append("| " + " | ".join(celdas) + " |")
    return "\n".join(lineas)


def _fila_resumen_memoria(resultado: Mapping[str, Any]) -> str:
    resumen = resultado.get("resumen")
    stats: Mapping[str, Any] = resumen if isinstance(resumen, Mapping) else {}
    banco = resultado.get("banco")
    datos_banco: Mapping[str, Any] = banco if isinstance(banco, Mapping) else {}
    n = stats.get("n", 0)
    aciertos = stats.get("aciertos", 0)
    inyeccion = stats.get("latencia_inyeccion_ms")
    celdas = [
        _etiqueta_modo(resultado.get("modo", "")),
        f"{datos_banco.get('id', '')} v{datos_banco.get('version', '')}",
        str(n),
        f"{aciertos}/{n}",
        _exactitud_con_ic(stats),
        _latencia(inyeccion, "p50"),
        _latencia(inyeccion, "p95"),
        str(resultado.get("contaminacion_perfiles", 0)),
        str(resultado.get("duplicados_residuales", 0)),
        _tokens(stats),
        _costo(stats),
        _porcentaje(stats.get("tasa_error")),
    ]
    return "| " + " | ".join(celdas) + " |"


def tabla_resumen_memoria(resultado: Mapping[str, Any]) -> str:
    """Tabla Markdown con la fila global de un resultado crudo del banco ``memoria``."""
    return "\n".join(
        [
            _ENCABEZADO_RESUMEN_MEMORIA,
            _SEPARADOR_RESUMEN_MEMORIA,
            _fila_resumen_memoria(resultado),
        ]
    )


def tabla_categorias_memoria(resultado: Mapping[str, Any]) -> str:
    """Tabla Markdown por categoría de un resultado crudo del banco ``memoria``."""
    por_categoria = resultado.get("por_categoria")
    categorias: Mapping[str, Any] = por_categoria if isinstance(por_categoria, Mapping) else {}
    lineas = [_ENCABEZADO_CATEGORIAS_MEMORIA, _SEPARADOR_CATEGORIAS_MEMORIA]
    for categoria in sorted(categorias):
        stats_brutas = categorias[categoria]
        stats: Mapping[str, Any] = stats_brutas if isinstance(stats_brutas, Mapping) else {}
        n = stats.get("n", 0)
        aciertos = stats.get("aciertos", 0)
        inyeccion = stats.get("latencia_inyeccion_ms")
        celdas = [
            str(categoria),
            str(n),
            f"{aciertos}/{n}",
            _exactitud_con_ic(stats),
            _latencia(inyeccion, "p50"),
            _latencia(inyeccion, "p95"),
            _tokens(stats),
            _costo(stats),
            _porcentaje(stats.get("tasa_error")),
        ]
        lineas.append("| " + " | ".join(celdas) + " |")
    return "\n".join(lineas)


def _es_resultado_memoria(resultado: Mapping[str, Any]) -> bool:
    banco = resultado.get("banco")
    return isinstance(banco, Mapping) and banco.get("id") == "memoria"


def tablas_markdown(resultado: Mapping[str, Any]) -> str:
    """Tabla global + tabla por categoría de un resultado crudo."""
    if _es_resultado_memoria(resultado):
        return tabla_resumen_memoria(resultado) + "\n\n" + tabla_categorias_memoria(resultado)
    return tabla_resumen(resultado) + "\n\n" + tabla_categorias(resultado)
