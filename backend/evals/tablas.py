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
_ENCABEZADO_RESUMEN_INTERRUPCION = (
    "| Modo | Banco | N | OK | FP VAD | FN VAD | Audio detenido "
    "| Persistido interrumpido | Contexto conservado "
    "| Detección p50/p95 (ms) | Envío p50/p95 (ms) |"
)
_SEPARADOR_RESUMEN_INTERRUPCION = "|---|---|---|---|---|---|---|---|---|---|---|"
_ENCABEZADO_CATEGORIAS_INTERRUPCION = "| Categoría | N | OK |"
_SEPARADOR_CATEGORIAS_INTERRUPCION = "|---|---|---|"
_ETIQUETAS_CONDICION = {
    "fake": "overhead propio sin red ni modelo",
    "opencode-go": "LLM/embeddings reales; audio simulado",
    "opencode-console": "real (audio real)",
}
_ENCABEZADO_RESUMEN_LATENCIA = (
    "| Modo | Condición | Banco | N | Estados | Interrupciones | Tasa de error (IC 95 %) "
    "| Primer audio p50/p95 (ms) | Total p50/p95 (ms) | Tokens (ent/sal) | Costo (USD) |"
)
_SEPARADOR_RESUMEN_LATENCIA = "|---|---|---|---|---|---|---|---|---|---|---|"
_ENCABEZADO_ESCENARIOS_LATENCIA = (
    "| Escenario | N | Estados | Primer audio p50/p95 (ms) | STT p50/p95 (ms) "
    "| Contexto p50/p95 (ms) | Primer delta p50/p95 (ms) | TTS p50/p95 (ms) "
    "| Total p50/p95 (ms) | Tasa de error (IC 95 %) | Costo (USD) |"
)
_SEPARADOR_ESCENARIOS_LATENCIA = "|---|---|---|---|---|---|---|---|---|---|---|"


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
        numero = float(valor)
        if numero != 0 and abs(numero) < 0.0001:
            return f"{numero:.8f}"
        return f"{numero:.4f}"
    return "no disponible"


def _aciertos(stats: Mapping[str, Any]) -> str:
    n = stats.get("n", 0)
    aciertos = stats.get("aciertos", 0)
    texto = f"{aciertos}/{n}"
    literal = stats.get("aciertos_literal")
    if isinstance(literal, int) and not isinstance(literal, bool):
        texto += f" (literal {literal}/{n})"
    return texto


def _fila_resumen(resultado: Mapping[str, Any]) -> str:
    resumen = resultado.get("resumen")
    stats: Mapping[str, Any] = resumen if isinstance(resumen, Mapping) else {}
    banco = resultado.get("banco")
    datos_banco: Mapping[str, Any] = banco if isinstance(banco, Mapping) else {}
    n = stats.get("n", 0)
    celdas = [
        _etiqueta_modo(resultado.get("modo", "")),
        f"{datos_banco.get('id', '')} v{datos_banco.get('version', '')}",
        str(n),
        _aciertos(stats),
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
        celdas = [
            str(categoria),
            str(stats.get("n", 0)),
            _aciertos(stats),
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
    inyeccion = stats.get("latencia_inyeccion_ms")
    celdas = [
        _etiqueta_modo(resultado.get("modo", "")),
        f"{datos_banco.get('id', '')} v{datos_banco.get('version', '')}",
        str(stats.get("n", 0)),
        _aciertos(stats),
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
        inyeccion = stats.get("latencia_inyeccion_ms")
        celdas = [
            str(categoria),
            str(stats.get("n", 0)),
            _aciertos(stats),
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


def _es_resultado_interrupcion(resultado: Mapping[str, Any]) -> bool:
    banco = resultado.get("banco")
    return isinstance(banco, Mapping) and banco.get("id") == "interrupcion"


def _es_resultado_latencia(resultado: Mapping[str, Any]) -> bool:
    banco = resultado.get("banco")
    return isinstance(banco, Mapping) and banco.get("id") == "latencia"


def _par_latencias(bloque: object) -> str:
    p50 = _latencia(bloque, "p50")
    p95 = _latencia(bloque, "p95")
    return f"{p50} / {p95}"


def _fila_resumen_interrupcion(resultado: Mapping[str, Any]) -> str:
    resumen = resultado.get("resumen")
    stats: Mapping[str, Any] = resumen if isinstance(resumen, Mapping) else {}
    banco = resultado.get("banco")
    datos_banco: Mapping[str, Any] = banco if isinstance(banco, Mapping) else {}
    vad = stats.get("vad")
    datos_vad: Mapping[str, Any] = vad if isinstance(vad, Mapping) else {}
    interrupcion = stats.get("interrupcion")
    datos_interrupcion: Mapping[str, Any] = (
        interrupcion if isinstance(interrupcion, Mapping) else {}
    )
    tiempos = stats.get("tiempos_ms")
    datos_tiempos: Mapping[str, Any] = tiempos if isinstance(tiempos, Mapping) else {}
    n = stats.get("n", 0)
    passed = stats.get("passed", 0)
    falsos_negativos = datos_vad.get("falsos_negativos", 0)
    documentados = datos_vad.get("falsos_negativos_documentados", 0)
    celda_fn = (
        f"{falsos_negativos} ({documentados} doc.)"
        if isinstance(documentados, int) and documentados > 0
        else str(falsos_negativos)
    )
    celda_audio = (
        f"{datos_interrupcion.get('audio_detenido', 0)}/"
        f"{datos_interrupcion.get('interrupciones_con_audio_sonando', 0)} "
        f"({_porcentaje(datos_interrupcion.get('porcentaje_audio_detenido'))})"
    )
    total_interrupciones = datos_interrupcion.get("n", 0)
    celda_persistido = (
        f"{datos_interrupcion.get('persistidas_interrumpido', 0)}/{total_interrupciones} "
        f"({_porcentaje(datos_interrupcion.get('porcentaje_persistido_interrumpido'))})"
    )
    celda_contexto = (
        f"{datos_interrupcion.get('contexto_conservado', 0)}/{total_interrupciones} "
        f"({_porcentaje(datos_interrupcion.get('porcentaje_contexto_conservado'))})"
    )
    celdas = [
        _etiqueta_modo(resultado.get("modo", "")),
        f"{datos_banco.get('id', '')} v{datos_banco.get('version', '')}",
        str(n),
        f"{passed}/{n}",
        str(datos_vad.get("falsos_positivos", 0)),
        celda_fn,
        celda_audio,
        celda_persistido,
        celda_contexto,
        _par_latencias(datos_tiempos.get("deteccion_inicio_ms")),
        _par_latencias(datos_tiempos.get("envio_fin_voz_ms")),
    ]
    return "| " + " | ".join(celdas) + " |"


def tabla_resumen_interrupcion(resultado: Mapping[str, Any]) -> str:
    """Tabla Markdown de la fila global de un resultado del banco ``interrupcion``."""
    return "\n".join(
        [
            _ENCABEZADO_RESUMEN_INTERRUPCION,
            _SEPARADOR_RESUMEN_INTERRUPCION,
            _fila_resumen_interrupcion(resultado),
        ]
    )


def tabla_categorias_interrupcion(resultado: Mapping[str, Any]) -> str:
    """Tabla Markdown por categoría de un resultado del banco ``interrupcion``."""
    resumen = resultado.get("resumen")
    stats: Mapping[str, Any] = resumen if isinstance(resumen, Mapping) else {}
    por_categoria = stats.get("por_categoria", resultado.get("por_categoria"))
    categorias: Mapping[str, Any] = por_categoria if isinstance(por_categoria, Mapping) else {}
    lineas = [_ENCABEZADO_CATEGORIAS_INTERRUPCION, _SEPARADOR_CATEGORIAS_INTERRUPCION]
    for categoria in sorted(categorias):
        datos = categorias[categoria]
        stats_categoria: Mapping[str, Any] = datos if isinstance(datos, Mapping) else {}
        n = stats_categoria.get("n", 0)
        passed = stats_categoria.get("passed", 0)
        lineas.append(f"| {categoria} | {n} | {passed}/{n} |")
    return "\n".join(lineas)


def _condicion_modo(modo: object) -> str:
    texto = str(modo)
    return _ETIQUETAS_CONDICION.get(texto, texto)


def _estados_texto(estados: object) -> str:
    if not isinstance(estados, Mapping):
        return "—"
    partes = [
        f"{estado} {cantidad}"
        for estado, cantidad in estados.items()
        if isinstance(cantidad, int) and not isinstance(cantidad, bool) and cantidad > 0
    ]
    return ", ".join(partes) if partes else "—"


def _tasa_error_con_ic(stats: Mapping[str, Any]) -> str:
    tasa = _porcentaje(stats.get("tasa_error"))
    ic = stats.get("tasa_error_ic95_wilson")
    if isinstance(ic, list) and len(ic) == 2:
        limite_inferior = _numero_porcentaje(ic[0])
        limite_superior = _numero_porcentaje(ic[1])
        if limite_inferior is not None and limite_superior is not None:
            return f"{tasa} [{limite_inferior}, {limite_superior}]"
    return tasa


def _fila_resumen_latencia(resultado: Mapping[str, Any]) -> str:
    resumen = resultado.get("resumen")
    stats: Mapping[str, Any] = resumen if isinstance(resumen, Mapping) else {}
    banco = resultado.get("banco")
    datos_banco: Mapping[str, Any] = banco if isinstance(banco, Mapping) else {}
    etapas = stats.get("etapas_ms")
    datos_etapas: Mapping[str, Any] = etapas if isinstance(etapas, Mapping) else {}
    interrupciones = stats.get("interrupciones", 0)
    celdas = [
        _etiqueta_modo(resultado.get("modo", "")),
        _condicion_modo(resultado.get("modo", "")),
        f"{datos_banco.get('id', '')} v{datos_banco.get('version', '')}",
        str(stats.get("n", 0)),
        _estados_texto(stats.get("estados")),
        str(interrupciones if isinstance(interrupciones, int) else 0),
        _tasa_error_con_ic(stats),
        _par_latencias(stats.get("primer_audio_ms")),
        _par_latencias(datos_etapas.get("total_ms")),
        _tokens(stats),
        _costo(stats),
    ]
    return "| " + " | ".join(celdas) + " |"


def tabla_resumen_latencia(resultado: Mapping[str, Any]) -> str:
    """Tabla Markdown con la fila global (condición, estados, etapas y costo)."""
    return "\n".join(
        [
            _ENCABEZADO_RESUMEN_LATENCIA,
            _SEPARADOR_RESUMEN_LATENCIA,
            _fila_resumen_latencia(resultado),
        ]
    )


def tabla_escenarios_latencia(resultado: Mapping[str, Any]) -> str:
    """Tabla Markdown por escenario con N, estados, p50/p95 por etapa y tasa de error."""
    por_escenario = resultado.get("por_escenario")
    escenarios: Mapping[str, Any] = por_escenario if isinstance(por_escenario, Mapping) else {}
    lineas = [_ENCABEZADO_ESCENARIOS_LATENCIA, _SEPARADOR_ESCENARIOS_LATENCIA]
    for escenario in sorted(escenarios):
        stats_brutas = escenarios[escenario]
        stats: Mapping[str, Any] = stats_brutas if isinstance(stats_brutas, Mapping) else {}
        etapas = stats.get("etapas_ms")
        datos_etapas: Mapping[str, Any] = etapas if isinstance(etapas, Mapping) else {}
        celdas = [
            str(escenario),
            str(stats.get("n", 0)),
            _estados_texto(stats.get("estados")),
            _par_latencias(stats.get("primer_audio_ms")),
            _par_latencias(datos_etapas.get("stt_ms")),
            _par_latencias(datos_etapas.get("contexto_ms")),
            _par_latencias(datos_etapas.get("primer_delta_ms")),
            _par_latencias(datos_etapas.get("tts_ms")),
            _par_latencias(datos_etapas.get("total_ms")),
            _tasa_error_con_ic(stats),
            _costo(stats),
        ]
        lineas.append("| " + " | ".join(celdas) + " |")
    return "\n".join(lineas)


def tablas_markdown(resultado: Mapping[str, Any]) -> str:
    """Tabla global + tabla por categoría de un resultado crudo."""
    if _es_resultado_memoria(resultado):
        return tabla_resumen_memoria(resultado) + "\n\n" + tabla_categorias_memoria(resultado)
    if _es_resultado_interrupcion(resultado):
        return (
            tabla_resumen_interrupcion(resultado)
            + "\n\n"
            + tabla_categorias_interrupcion(resultado)
        )
    if _es_resultado_latencia(resultado):
        return tabla_resumen_latencia(resultado) + "\n\n" + tabla_escenarios_latencia(resultado)
    return tabla_resumen(resultado) + "\n\n" + tabla_categorias(resultado)
