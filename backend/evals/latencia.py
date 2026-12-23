"""Banco ``latencia`` de Vox: validación offline, arnés y agregación de latencia/costo.

El banco define un conjunto fijo de **Turnos** de medición (sin Herramienta, con una
Herramienta, con varias frases TTS, interrumpido, fallido y con inyección de Memoria)
que se ejecutan N repeticiones contra el backend real y el **Proveedor falso**. El
arnés agrega, por escenario y global, distribución de estados, tiempo a primer audio,
p50/p95 por etapa (`stt_ms`, `contexto_ms`, `primer_delta_ms`, `tts_ms`, `total_ms`),
tokens, costo (con tabla de precios versionada o ``None``) y tasa de error con IC de
Wilson.
"""

from __future__ import annotations

import json
import os
import platform
import re
import sys
import time
import uuid
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeGuard
from urllib.parse import urlsplit

from evals.arnes import (
    DATABASE_URL_POR_DEFECTO,
    PROVIDER_TIMEOUT_SEGUNDOS,
    TIMEOUT_EVENTO_SEGUNDOS,
    TIMEOUT_TOTAL_CASO_SEGUNDOS,
    TIMEOUT_TURN_METRICS_SEGUNDOS,
    _config_proveedor,
    _contar_extracciones,
    _esperar_turn_metrics,
    _LectorWS,
    _preparar_fake,
    _resumen_turn_metrics,
    capturar_logs_vox,
    commit_actual,
    wav_minimo,
)
from evals.esquema import (
    ESTADOS_TURNO,
    HERRAMIENTAS_REGISTRO,
    _validar_chat_replies,
    _validar_guion_generico,
    resumen_banco,
)
from evals.estadistica import ic_wilson_redondeado, resumen_latencia
from evals.resultados import MODELOS_FAKE, SCHEMA_RESULTADO_VERSION
from tests.fake_provider import FakeProvider

CATEGORIAS_LATENCIA: tuple[str, ...] = (
    "sin_herramienta",
    "una_herramienta",
    "varias_frases_tts",
    "interrumpido",
    "fallido",
    "memoria_con_inyeccion",
)
TOTAL_ESCENARIOS_LATENCIA = len(CATEGORIAS_LATENCIA)
REPETICIONES_MIN_PUBLICADAS = 20
ETAPAS_MS: tuple[str, ...] = ("stt_ms", "contexto_ms", "primer_delta_ms", "tts_ms", "total_ms")
CRITERIO_LATENCIA_REAL = "equivalencia-latencia-real-v1"
_REGLA_LATENCIA_REAL = (
    "En modo opencode-go se relajan solo las expectativas derivadas del guion fake: el "
    "numero exacto de frases TTS no se exige (se exige al menos 1 audio emitido en los "
    "escenarios completados y al menos 2 en varias_frases_tts, porque el texto lo decide "
    "el modelo real) y en memoria_con_inyeccion se exige ademas "
    "modo_recuperacion='vectorial'. Siguen estrictos el estado del Turno, las Herramientas "
    "esperadas/ausentes, el codigo de error del Turno fallido, recuerdos_inyectados_min y "
    "el cancel enviado en interrumpido. El resultado literal del grader original se "
    "conserva en casos[].grader_literal y en aciertos_literal."
)
_ESTADOS_RESULTADO: tuple[str, ...] = ("completado", "interrumpido", "fallido", "error")
_MODOS_ERROR_FAKE: frozenset[str] = frozenset(
    {"401", "402", "403", "429", "500", "insufficient_quota"}
)
_CLAVES_CASO = frozenset(
    {
        "id",
        "categoria",
        "idioma",
        "zona_horaria",
        "enunciado",
        "guion_fake",
        "precarga",
        "esperado",
        "notas",
    }
)
_CLAVES_ESPERADO = frozenset(
    {
        "estado_turno",
        "herramientas",
        "codigo_error_turno",
        "frases_tts",
        "recuerdos_inyectados_min",
        "cancelar_tras",
    }
)
_CLAVES_PRECARGA = frozenset({"enunciado", "guion_fake"})
_CANCELAR_TRAS = frozenset({"primer_delta", "primer_audio"})
_PATRON_FRASE = re.compile(r"[.!?…]+(?:\s|$)")
_PATRON_PALABRA = re.compile(r"\S+\s*")

# ---------------------------------------------------------------------------
# Validación offline
# ---------------------------------------------------------------------------


def _es_entero(valor: object) -> TypeGuard[int]:
    return isinstance(valor, int) and not isinstance(valor, bool)


def _entero_o_none(valor: object) -> int | None:
    if isinstance(valor, int) and not isinstance(valor, bool):
        return valor
    return None


def _es_numero_positivo(valor: object) -> bool:
    return isinstance(valor, int | float) and not isinstance(valor, bool) and valor > 0


def _argumentos_llamada(llamada: Mapping[str, Any]) -> Mapping[str, Any]:
    argumentos = llamada.get("arguments", {})
    if isinstance(argumentos, str):
        try:
            parseado = json.loads(argumentos or "{}")
        except json.JSONDecodeError:
            return {}
        return parseado if isinstance(parseado, Mapping) else {}
    return argumentos if isinstance(argumentos, Mapping) else {}


def _guion_inyecta_error(guion: Mapping[str, Any]) -> bool:
    modo = guion.get("mode")
    if isinstance(modo, str) and modo in _MODOS_ERROR_FAKE:
        return True
    por_ruta = guion.get("mode_por_ruta")
    if isinstance(por_ruta, Mapping):
        return any(
            isinstance(valor, str) and valor in _MODOS_ERROR_FAKE for valor in por_ruta.values()
        )
    return False


def _reply_principal(guion: Mapping[str, Any]) -> Mapping[str, Any] | None:
    replies = guion.get("chat_replies")
    if not isinstance(replies, list):
        return None
    for reply in replies:
        if isinstance(reply, Mapping):
            return reply
    return None


def _texto_reply(reply: Mapping[str, Any]) -> str:
    piezas = reply.get("piezas")
    if isinstance(piezas, list) and all(isinstance(pieza, str) for pieza in piezas):
        return "".join(piezas)
    texto = reply.get("texto")
    return texto if isinstance(texto, str) else ""


def _contar_frases(texto: str) -> int:
    return len(_PATRON_FRASE.findall(texto))


def _num_fragmentos(reply: Mapping[str, Any]) -> int:
    piezas = reply.get("piezas")
    if isinstance(piezas, list):
        return len(piezas)
    return len(_PATRON_PALABRA.findall(_texto_reply(reply)))


def _validar_precarga(
    precarga: object, *, prefijo: str, errores: list[str]
) -> list[tuple[str, dict[str, Any]]]:
    if not isinstance(precarga, dict) or not precarga:
        errores.append(
            f"{prefijo}: memoria_con_inyeccion necesita 'precarga.guion_fake' para guardar "
            "un Recuerdo antes del Turno medido"
        )
        return []
    desconocidas = sorted(set(precarga) - _CLAVES_PRECARGA)
    if desconocidas:
        errores.append(f"{prefijo}: precarga tiene claves desconocidas {desconocidas}")
    guion = precarga.get("guion_fake")
    if not isinstance(guion, dict) or not guion:
        errores.append(f"{prefijo}: precarga.guion_fake debe ser un objeto no vacío")
        return []
    _validar_guion_generico(guion, prefijo=f"{prefijo}: precarga", errores=errores)
    llamadas = _validar_chat_replies(guion, prefijo=f"{prefijo}: precarga", errores=errores)
    return llamadas


def validar_banco_latencia(datos: Mapping[str, Any], *, nombre: str = "banco") -> list[str]:
    """Valida composición, expectativas y coherencia del banco ``latencia``."""
    errores: list[str] = []
    casos = datos.get("casos")
    if not isinstance(casos, list):
        return errores
    if len(casos) != TOTAL_ESCENARIOS_LATENCIA:
        errores.append(
            f"{nombre}: el banco latencia debe tener {TOTAL_ESCENARIOS_LATENCIA} escenarios "
            f"(uno por categoría); hay {len(casos)}"
        )
    categorias_vistas: list[str] = []
    for indice, caso in enumerate(casos):
        if not isinstance(caso, dict):
            continue
        caso_id = caso.get("id")
        prefijo = (
            f"{nombre}: caso '{caso_id}'"
            if isinstance(caso_id, str)
            else f"{nombre}: casos[{indice}]"
        )
        desconocidas = sorted(set(caso) - _CLAVES_CASO)
        if desconocidas:
            errores.append(f"{prefijo}: claves desconocidas {desconocidas}")
        categoria = caso.get("categoria")
        if isinstance(categoria, str):
            categorias_vistas.append(categoria)
            if categoria not in CATEGORIAS_LATENCIA:
                errores.append(
                    f"{prefijo}: categoría '{categoria}' no es una de {list(CATEGORIAS_LATENCIA)}"
                )
        guion = caso.get("guion_fake")
        guion_valido: dict[str, Any] = guion if isinstance(guion, dict) else {}
        llamadas = _validar_chat_replies(guion_valido, prefijo=prefijo, errores=errores)
        nombres_guion = [nombre_llamada for nombre_llamada, _ in llamadas]

        esperado = caso.get("esperado")
        if not isinstance(esperado, dict):
            continue
        desconocidas_esperado = sorted(set(esperado) - _CLAVES_ESPERADO)
        if desconocidas_esperado:
            errores.append(f"{prefijo}: esperado tiene claves desconocidas {desconocidas_esperado}")
        estado = esperado.get("estado_turno")
        if estado not in ESTADOS_TURNO:
            errores.append(
                f"{prefijo}: esperado.estado_turno debe ser uno de {list(ESTADOS_TURNO)}"
            )
        herramientas = esperado.get("herramientas")
        if not isinstance(herramientas, list) or not all(isinstance(h, str) for h in herramientas):
            errores.append(f"{prefijo}: esperado.herramientas debe ser una lista de nombres")
            herramientas = []
        else:
            for nombre_herramienta in herramientas:
                if nombre_herramienta not in HERRAMIENTAS_REGISTRO:
                    errores.append(
                        f"{prefijo}: herramienta '{nombre_herramienta}' no existe en el registro"
                    )
            if herramientas != nombres_guion:
                errores.append(
                    f"{prefijo}: las herramientas esperadas {herramientas} no coinciden con las "
                    f"del guion_fake {nombres_guion}"
                )

        codigo_error = esperado.get("codigo_error_turno")
        if "codigo_error_turno" in esperado and (
            not isinstance(codigo_error, str) or not codigo_error.strip()
        ):
            errores.append(f"{prefijo}: esperado.codigo_error_turno debe ser texto no vacío")
        if estado == "fallido" and not (isinstance(codigo_error, str) and codigo_error.strip()):
            errores.append(
                f"{prefijo}: esperado.codigo_error_turno es obligatorio cuando el Turno es fallido"
            )

        if "frases_tts" in esperado and (
            not _es_entero(esperado.get("frases_tts")) or esperado["frases_tts"] < 1
        ):
            errores.append(f"{prefijo}: esperado.frases_tts debe ser un entero >= 1")
        if "recuerdos_inyectados_min" in esperado and (
            not _es_entero(esperado.get("recuerdos_inyectados_min"))
            or esperado["recuerdos_inyectados_min"] < 0
        ):
            errores.append(f"{prefijo}: esperado.recuerdos_inyectados_min debe ser un entero >= 0")

        cancelar_tras = esperado.get("cancelar_tras")
        if "cancelar_tras" in esperado and cancelar_tras not in _CANCELAR_TRAS:
            errores.append(
                f"{prefijo}: esperado.cancelar_tras debe ser uno de {sorted(_CANCELAR_TRAS)}"
            )

        inyecta_error = _guion_inyecta_error(guion_valido)
        if estado == "fallido" and not inyecta_error:
            errores.append(
                f"{prefijo}: un Turno fallido debe inyectar un error en guion_fake "
                "(mode o mode_por_ruta con modo de error)"
            )
        if estado != "fallido" and inyecta_error:
            errores.append(
                f"{prefijo}: guion_fake inyecta un error pero esperado.estado_turno no es fallido"
            )

        if categoria == "sin_herramienta":
            if estado != "completado":
                errores.append(f"{prefijo}: sin_herramienta debe esperar estado completado")
            if herramientas:
                errores.append(f"{prefijo}: sin_herramienta no debe llamar Herramientas")
        elif categoria == "una_herramienta":
            if estado != "completado":
                errores.append(f"{prefijo}: una_herramienta debe esperar estado completado")
            if len(herramientas) != 1:
                errores.append(
                    f"{prefijo}: una_herramienta debe esperar exactamente una Herramienta"
                )
        elif categoria == "varias_frases_tts":
            if estado != "completado":
                errores.append(f"{prefijo}: varias_frases_tts debe esperar estado completado")
            frases = esperado.get("frases_tts")
            if not _es_entero(frases) or frases < 3:
                errores.append(f"{prefijo}: varias_frases_tts exige esperado.frases_tts >= 3")
            reply = _reply_principal(guion_valido)
            if reply is not None and _contar_frases(_texto_reply(reply)) < 3:
                errores.append(
                    f"{prefijo}: varias_frases_tts necesita al menos 3 frases en la "
                    "respuesta guionizada"
                )
        elif categoria == "interrumpido":
            if estado != "interrumpido":
                errores.append(f"{prefijo}: interrumpido debe esperar estado interrumpido")
            if cancelar_tras not in _CANCELAR_TRAS:
                errores.append(f"{prefijo}: interrumpido exige esperado.cancelar_tras")
            reply = _reply_principal(guion_valido)
            if reply is None or not _es_numero_positivo(reply.get("retraso")):
                errores.append(
                    f"{prefijo}: interrumpido necesita guion_fake.chat_replies[0].retraso > 0 para "
                    "cancelar durante el streaming"
                )
            elif _num_fragmentos(reply) < 2:
                errores.append(
                    f"{prefijo}: interrumpido necesita al menos 2 fragmentos en la respuesta "
                    "guionizada para cancelar durante el streaming"
                )
            elif cancelar_tras == "primer_audio" and _contar_frases(_texto_reply(reply)) < 2:
                errores.append(
                    f"{prefijo}: interrumpido tras primer audio necesita al menos 2 frases para "
                    "que quede streaming pendiente al cancelar"
                )
        elif categoria == "fallido":
            if estado != "fallido":
                errores.append(f"{prefijo}: fallido debe esperar estado fallido")
        elif categoria == "memoria_con_inyeccion":
            if estado != "completado":
                errores.append(f"{prefijo}: memoria_con_inyeccion debe esperar estado completado")
            minimo = esperado.get("recuerdos_inyectados_min")
            if not _es_entero(minimo) or minimo < 1:
                errores.append(
                    f"{prefijo}: memoria_con_inyeccion exige esperado.recuerdos_inyectados_min >= 1"
                )
            llamadas_precarga = _validar_precarga(
                caso.get("precarga"), prefijo=prefijo, errores=errores
            )
            guarda = any(
                nombre == "recuerdo"
                and _argumentos_llamada(llamada_bruta).get("accion") == "guardar"
                and isinstance(_argumentos_llamada(llamada_bruta).get("contenido"), str)
                and str(_argumentos_llamada(llamada_bruta).get("contenido")).strip()
                for reply in (
                    caso.get("precarga", {}).get("guion_fake", {}).get("chat_replies", [])
                    if isinstance(caso.get("precarga"), Mapping)
                    and isinstance(caso.get("precarga", {}).get("guion_fake"), Mapping)
                    else []
                )
                if isinstance(reply, Mapping)
                for llamada_bruta in reply.get("tool_calls", [])
                if isinstance(llamada_bruta, Mapping)
                for nombre in [str(llamada_bruta.get("name", ""))]
            )
            if not llamadas_precarga or not guarda:
                errores.append(
                    f"{prefijo}: precarga debe guardar un Recuerdo con la Herramienta recuerdo "
                    "(accion guardar y contenido no vacío)"
                )
        else:
            if cancelar_tras is not None:
                errores.append(
                    f"{prefijo}: esperado.cancelar_tras solo aplica a escenarios interrumpidos"
                )

    faltantes = [
        categoria for categoria in CATEGORIAS_LATENCIA if categoria not in categorias_vistas
    ]
    if faltantes:
        errores.append(f"{nombre}: faltan escenarios de las categorías {faltantes}")
    duplicadas = sorted(
        categoria for categoria, conteo in Counter(categorias_vistas).items() if conteo > 1
    )
    if duplicadas:
        errores.append(f"{nombre}: categorías duplicadas en el banco latencia: {duplicadas}")
    return errores


# ---------------------------------------------------------------------------
# Condiciones del entorno y agregación
# ---------------------------------------------------------------------------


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


def _numero(valor: object) -> float | None:
    if isinstance(valor, int | float) and not isinstance(valor, bool):
        return float(valor)
    return None


def _resumen_etapa(valores: Sequence[float]) -> dict[str, Any]:
    base = resumen_latencia(valores)
    return {
        "n": len(valores),
        "p50": base["p50"],
        "p95": base["p95"],
        "media": round(sum(valores) / len(valores), 2) if valores else None,
    }


def _tokens_de_uso(uso: object) -> dict[str, Any]:
    if not isinstance(uso, Mapping) or uso.get("disponible") is not True:
        return {"entrada": None, "salida": None, "total": None, "disponible": False}
    entrada = uso.get("entrada_tokens")
    salida = uso.get("salida_tokens")
    total = uso.get("total_tokens")
    return {
        "entrada": entrada if _es_entero(entrada) else None,
        "salida": salida if _es_entero(salida) else None,
        "total": total if _es_entero(total) else None,
        "disponible": True,
    }


def _tokens_de_casos_latencia(casos: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    entrada: int | None = None
    salida: int | None = None
    total: int | None = None
    disponible = False
    for caso in casos:
        tokens = caso.get("tokens")
        if not isinstance(tokens, Mapping):
            continue
        if tokens.get("disponible") is True:
            disponible = True
        valor_entrada = _entero_o_none(tokens.get("entrada"))
        if valor_entrada is not None:
            entrada = valor_entrada if entrada is None else entrada + valor_entrada
        valor_salida = _entero_o_none(tokens.get("salida"))
        if valor_salida is not None:
            salida = valor_salida if salida is None else salida + valor_salida
        valor_total = _entero_o_none(tokens.get("total"))
        if valor_total is not None:
            total = valor_total if total is None else total + valor_total
    if not disponible:
        return {"entrada": None, "salida": None, "total": None, "disponible": False}
    return {"entrada": entrada, "salida": salida, "total": total, "disponible": True}


def _costo_de_casos(casos: Sequence[Mapping[str, Any]]) -> float | None:
    if not casos:
        return None
    costos: list[float] = []
    for caso in casos:
        costo = _numero(caso.get("costo_usd"))
        if costo is None:
            return None
        costos.append(costo)
    return round(sum(costos), 8)


def resumen_latencia_casos(casos: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Agregados de latencia y costo de un conjunto de casos o escenarios."""
    n = len(casos)
    conteo = Counter(str(caso.get("estado", "error")) for caso in casos)
    estados = {estado: conteo.get(estado, 0) for estado in _ESTADOS_RESULTADO}
    for estado, cantidad in conteo.items():
        if estado not in estados:
            estados[estado] = cantidad
    fallidos = conteo.get("fallido", 0)
    aciertos = sum(1 for caso in casos if caso.get("passed") is True)
    primer_audio = [
        valor for caso in casos if (valor := _numero(caso.get("primer_audio_ms"))) is not None
    ]
    etapas = {
        etapa: _resumen_etapa(
            [valor for caso in casos if (valor := _numero(caso.get(etapa))) is not None]
        )
        for etapa in ETAPAS_MS
    }
    costo = _costo_de_casos(casos)
    return {
        "n": n,
        "intentos": n,
        "aciertos": aciertos,
        "estados": estados,
        "fallidos": fallidos,
        "interrupciones": conteo.get("interrumpido", 0),
        "errores": conteo.get("error", 0),
        "tasa_error": round(fallidos / n, 4) if n else 0.0,
        "tasa_error_ic95_wilson": ic_wilson_redondeado(fallidos, n),
        "primer_audio_ms": _resumen_etapa(primer_audio),
        "etapas_ms": etapas,
        "tokens": _tokens_de_casos_latencia(casos),
        "costo_usd": costo,
        "costo_medio_usd": round(costo / n, 8) if costo is not None and n else None,
    }


def _costo_de_caso(
    tokens: Mapping[str, Any],
    precios: Mapping[str, Any] | None,
    modelo_chat: str | None,
) -> float | None:
    if precios is None or not modelo_chat or tokens.get("disponible") is not True:
        return None
    modelos = precios.get("modelos")
    if not isinstance(modelos, Mapping):
        return None
    info = modelos.get(modelo_chat)
    if not isinstance(info, Mapping):
        return None
    precio_entrada = _numero(info.get("entrada_usd_por_millon"))
    precio_salida = _numero(info.get("salida_usd_por_millon"))
    entrada = _entero_o_none(tokens.get("entrada"))
    salida = _entero_o_none(tokens.get("salida"))
    if precio_entrada is None or precio_salida is None or entrada is None or salida is None:
        return None
    return round(
        entrada * precio_entrada / 1_000_000 + salida * precio_salida / 1_000_000,
        8,
    )


def construir_resultado_latencia(
    *,
    banco: Mapping[str, Any],
    modo: str,
    semilla: int,
    repeticiones: int,
    max_casos: int | None,
    casos: Sequence[Mapping[str, Any]],
    fecha: str,
    commit: str,
    condiciones: Mapping[str, Any] | None = None,
    proveedor: str = "fake",
    modelos: Mapping[str, str] | None = None,
    presupuesto_max_usd: float | None = None,
    tabla_precios: Mapping[str, Any] | None = None,
    uso_proveedor: Mapping[str, Any] | None = None,
    configuracion_extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Arma el resultado crudo del banco ``latencia`` (global y por escenario)."""
    por_escenario: dict[str, Any] = {}
    categorias = sorted({str(caso.get("categoria", "")) for caso in casos})
    for categoria in categorias:
        de_escenario = [caso for caso in casos if str(caso.get("categoria", "")) == categoria]
        por_escenario[categoria] = resumen_latencia_casos(de_escenario)
    configuracion: dict[str, Any] = {
        "semilla": semilla,
        "repeticiones": repeticiones,
        "max_casos": max_casos,
        "presupuesto_max_usd": presupuesto_max_usd,
        "calentamiento": 1,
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
        "tabla_precios": dict(tabla_precios) if tabla_precios is not None else None,
        "configuracion": configuracion,
        "resumen": resumen_latencia_casos(casos),
        "por_escenario": por_escenario,
        "casos": [dict(caso) for caso in casos],
    }
    if uso_proveedor is not None:
        resultado["uso_proveedor"] = dict(uso_proveedor)
    return resultado


# ---------------------------------------------------------------------------
# Arnés contra el backend real con Proveedor falso
# ---------------------------------------------------------------------------


def _esperar_quiescencia(
    fake: FakeProvider, *, timeout: float = 2.0, intervalo: float = 0.02
) -> None:
    """Espera a que el registro de peticiones del Proveedor falso deje de cambiar."""
    limite = time.monotonic() + timeout
    conteo = len(fake.requests)
    estable = 0
    while time.monotonic() < limite:
        time.sleep(intervalo)
        nuevo = len(fake.requests)
        if nuevo == conteo:
            estable += 1
            if estable >= 2:
                return
        else:
            conteo = nuevo
            estable = 0


def _ejecutar_turno_latencia(
    *,
    guion: Mapping[str, Any],
    enunciado: str,
    perfil_id: str,
    idioma: str,
    zona_horaria: str,
    client: Any,
    fake: FakeProvider,
    eventos_log: Sequence[Mapping[str, Any]],
    cancelar_tras: str | None,
) -> dict[str, Any]:
    """Ejecuta un Turno por WebSocket (con cancel opcional) y captura eventos y métricas."""
    extracciones_previas = _contar_extracciones(fake)
    _preparar_fake(fake, guion, enunciado)
    inicio = time.perf_counter()
    eventos: list[dict[str, Any]] = []
    error_caso: dict[str, Any] | None = None
    turno_id: str | None = None
    estado_evento: str | None = None
    codigo_error_evento: str | None = None
    cancel_enviado = False
    metrics_linea: dict[str, Any] | None = None
    try:
        with client.websocket_connect("/ws/conversation") as ws:
            lector = _LectorWS(ws)
            ws.send_json(
                {
                    "type": "session.init",
                    "perfil_id": perfil_id,
                    "idioma": idioma,
                    "zona_horaria": zona_horaria,
                    "conversacion_id": None,
                    "proveedor": _config_proveedor(guion, fake),
                }
            )
            listo = lector.recibir(TIMEOUT_EVENTO_SEGUNDOS)
            if listo.get("type") != "session.ready":
                codigo = "sesion_rechazada"
                if isinstance(listo.get("error"), Mapping):
                    codigo = str(listo["error"].get("code", codigo))
                error_caso = {"tipo": "arnes", "codigo": codigo}
            else:
                ws.send_json(
                    {"type": "utterance", "mime": "audio/wav", "modo": "pulsar_para_hablar"}
                )
                ws.send_bytes(wav_minimo())
                limite = time.monotonic() + TIMEOUT_TOTAL_CASO_SEGUNDOS
                while True:
                    restante = limite - time.monotonic()
                    if restante <= 0:
                        raise TimeoutError("tiempo agotado esperando el fin del Turno")
                    evento = lector.recibir(min(TIMEOUT_EVENTO_SEGUNDOS, restante))
                    eventos.append(evento)
                    tipo = evento.get("type")
                    if tipo == "turn.accepted":
                        turno_bruto = evento.get("turno_id")
                        turno_id = str(turno_bruto) if turno_bruto is not None else None
                    elif not cancel_enviado and (
                        (tipo == "assistant.audio" and cancelar_tras == "primer_audio")
                        or (tipo == "assistant.delta" and cancelar_tras == "primer_delta")
                    ):
                        ws.send_json({"type": "cancel", "turno_id": turno_id})
                        cancel_enviado = True
                    elif tipo == "assistant.done":
                        status = evento.get("status")
                        estado_evento = status if isinstance(status, str) else None
                        break
                    elif tipo == "turn.failed":
                        codigo_error_evento = str(evento.get("code", "desconocido"))
                        estado_evento = "fallido"
                        break
                    elif tipo == "error":
                        codigo = "error_ws"
                        if isinstance(evento.get("error"), Mapping):
                            codigo = str(evento["error"].get("code", codigo))
                        error_caso = {"tipo": "arnes", "codigo": codigo}
                        break
            if turno_id is not None:
                metrics_linea = _esperar_turn_metrics(
                    eventos_log, turno_id, timeout=TIMEOUT_TURN_METRICS_SEGUNDOS
                )
                if metrics_linea is None and error_caso is None:
                    error_caso = {"tipo": "arnes", "codigo": "sin_turn_metrics"}
            estado_metricas = (
                metrics_linea.get("estado") if isinstance(metrics_linea, Mapping) else None
            )
            if error_caso is None and estado_metricas in {"completado", "interrumpido"}:
                _contar_extracciones_hasta(fake, extracciones_previas)
                _esperar_quiescencia(fake)
    except Exception as exc:
        error_caso = {
            "tipo": "arnes",
            "codigo": "excepcion",
            "detalle": f"{type(exc).__name__}: {str(exc)[:200]}",
        }
    fin = time.perf_counter()
    return {
        "eventos": eventos,
        "estado_evento": estado_evento,
        "codigo_error_evento": codigo_error_evento,
        "cancel_enviado": cancel_enviado,
        "error": error_caso,
        "turno_id": turno_id,
        "metrics": metrics_linea,
        "inicio": inicio,
        "fin": fin,
    }


def _contar_extracciones_hasta(fake: FakeProvider, previas: int, *, timeout: float = 2.0) -> None:
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        if _contar_extracciones(fake) > previas:
            return
        time.sleep(0.01)


def _evaluar_expectativas_latencia(
    caso: Mapping[str, Any], observado: Mapping[str, Any], *, real: bool = False
) -> list[str]:
    errores: list[str] = []
    esperado_bruto = caso.get("esperado")
    esperado: Mapping[str, Any] = esperado_bruto if isinstance(esperado_bruto, Mapping) else {}
    estado_esperado = esperado.get("estado_turno")
    if estado_esperado is not None and observado.get("estado") != estado_esperado:
        errores.append(
            f"estado esperado '{estado_esperado}', observado '{observado.get('estado')}'"
        )
    herramientas_brutas = esperado.get("herramientas")
    herramientas_esperadas = (
        [str(nombre) for nombre in herramientas_brutas]
        if isinstance(herramientas_brutas, list)
        else []
    )
    if list(observado.get("herramientas_llamadas") or []) != herramientas_esperadas:
        errores.append(
            f"Herramientas esperadas {herramientas_esperadas}, observadas "
            f"{observado.get('herramientas_llamadas')}"
        )
    codigo_esperado = esperado.get("codigo_error_turno")
    if isinstance(codigo_esperado, str) and observado.get("error_code") != codigo_esperado:
        errores.append(
            f"código de error esperado '{codigo_esperado}', observado "
            f"'{observado.get('error_code')}'"
        )
    frases_esperadas = esperado.get("frases_tts")
    if _es_entero(frases_esperadas):
        if real:
            minimo_frases = 2 if caso.get("categoria") == "varias_frases_tts" else 1
            frases_observadas = _entero_o_none(observado.get("frases_tts"))
            if frases_observadas is None or frases_observadas < minimo_frases:
                errores.append(
                    f"frases TTS: se esperaban al menos {minimo_frases} audios (guion fake "
                    f"{frases_esperadas}), observados {observado.get('frases_tts')}"
                )
        elif observado.get("frases_tts") != frases_esperadas:
            errores.append(
                f"frases TTS esperadas {frases_esperadas}, observadas {observado.get('frases_tts')}"
            )
    minimo = _entero_o_none(esperado.get("recuerdos_inyectados_min"))
    if minimo is not None:
        inyectados = _entero_o_none(observado.get("recuerdos_inyectados"))
        if inyectados is None or inyectados < minimo:
            errores.append(
                f"Recuerdos inyectados {observado.get('recuerdos_inyectados')} por debajo del "
                f"mínimo {minimo}"
            )
    if real and caso.get("categoria") == "memoria_con_inyeccion":
        modo_recuperacion = observado.get("modo_recuperacion")
        if modo_recuperacion != "vectorial":
            errores.append(
                f"modo de recuperación esperado 'vectorial', observado '{modo_recuperacion}'"
            )
    if esperado.get("cancelar_tras") is not None and observado.get("cancel_enviado") is not True:
        errores.append("no se envió cancel durante el Turno interrumpido")
    return errores


def _resultado_caso_error(
    *,
    caso: Mapping[str, Any],
    repeticion: int,
    error: Mapping[str, Any],
    duracion_ms: float,
) -> dict[str, Any]:
    return {
        "id": str(caso.get("id", "")),
        "categoria": str(caso.get("categoria", "")),
        "repeticion": repeticion,
        "passed": False,
        "estado": "error",
        "error": dict(error),
        "errores": [],
        "error_code": None,
        "herramientas_llamadas": [],
        "frases_tts": 0,
        "interrumpido": False,
        "cancel_enviado": False,
        "recuerdos_inyectados": None,
        "modo_recuperacion": None,
        "latencia_ms": duracion_ms,
        "stt_ms": None,
        "contexto_ms": None,
        "primer_delta_ms": None,
        "tts_ms": None,
        "primer_audio_ms": None,
        "total_ms": None,
        "tokens": _tokens_de_uso(None),
        "costo_usd": None,
        "turn_metrics": None,
    }


def _ejecutar_caso_latencia(
    *,
    caso: Mapping[str, Any],
    repeticion: int,
    client: Any,
    fake: FakeProvider,
    eventos_log: Sequence[Mapping[str, Any]],
    precios: Mapping[str, Any] | None,
    modelo_chat: str | None,
) -> dict[str, Any]:
    perfil_id = str(uuid.uuid4())
    idioma = str(caso.get("idioma", "es"))
    zona_horaria = str(caso.get("zona_horaria", "Europe/Madrid"))
    enunciado = str(caso.get("enunciado", ""))
    guion_bruto = caso.get("guion_fake")
    guion: Mapping[str, Any] = guion_bruto if isinstance(guion_bruto, Mapping) else {}
    categoria = str(caso.get("categoria", ""))
    esperado_bruto = caso.get("esperado")
    esperado: Mapping[str, Any] = esperado_bruto if isinstance(esperado_bruto, Mapping) else {}

    error_caso: dict[str, Any] | None = None
    if categoria == "memoria_con_inyeccion":
        precarga_bruta = caso.get("precarga")
        precarga: Mapping[str, Any] = precarga_bruta if isinstance(precarga_bruta, Mapping) else {}
        guion_precarga_bruto = precarga.get("guion_fake")
        guion_precarga: Mapping[str, Any] = (
            guion_precarga_bruto if isinstance(guion_precarga_bruto, Mapping) else {}
        )
        turno_precarga = _ejecutar_turno_latencia(
            guion=guion_precarga,
            enunciado=str(precarga.get("enunciado", "recuerda que vivo en Rosario")),
            perfil_id=perfil_id,
            idioma=idioma,
            zona_horaria=zona_horaria,
            client=client,
            fake=fake,
            eventos_log=eventos_log,
            cancelar_tras=None,
        )
        metrics_precarga = turno_precarga["metrics"]
        estado_precarga = (
            metrics_precarga.get("estado")
            if isinstance(metrics_precarga, Mapping)
            else turno_precarga["estado_evento"]
        )
        if turno_precarga["error"] is not None or estado_precarga != "completado":
            error_caso = {"tipo": "arnes", "codigo": "precarga_fallida"}
        else:
            respuesta = client.get("/api/memories", headers={"X-Vox-Profile": perfil_id})
            if respuesta.status_code != 200 or not respuesta.json():
                error_caso = {"tipo": "arnes", "codigo": "precarga_sin_recuerdo"}
    cancelar_tras = esperado.get("cancelar_tras")
    turno = None
    if error_caso is None:
        turno = _ejecutar_turno_latencia(
            guion=guion,
            enunciado=enunciado,
            perfil_id=perfil_id,
            idioma=idioma,
            zona_horaria=zona_horaria,
            client=client,
            fake=fake,
            eventos_log=eventos_log,
            cancelar_tras=cancelar_tras if isinstance(cancelar_tras, str) else None,
        )
        if turno["error"] is not None:
            error_caso = dict(turno["error"])
        elif not isinstance(turno["metrics"], Mapping):
            error_caso = {"tipo": "arnes", "codigo": "sin_turn_metrics"}

    if error_caso is not None or turno is None:
        duracion = round((turno["fin"] - turno["inicio"]) * 1000, 2) if turno is not None else 0.0
        return _resultado_caso_error(
            caso=caso,
            repeticion=repeticion,
            error=error_caso or {"tipo": "arnes", "codigo": "desconocido"},
            duracion_ms=duracion,
        )

    metrics_linea = turno["metrics"]
    assert isinstance(metrics_linea, Mapping)
    metrics_resumen = _resumen_turn_metrics(metrics_linea)
    estado_bruto = metrics_linea.get("estado") or turno["estado_evento"]
    estado = estado_bruto if isinstance(estado_bruto, str) else "error"
    error_code = metrics_linea.get("error_code") or turno["codigo_error_evento"]
    if not isinstance(error_code, str):
        error_code = None
    eventos = turno["eventos"]
    herramientas_llamadas = [
        str(evento.get("tool", ""))
        for evento in eventos
        if evento.get("type") == "tool.activity" and evento.get("phase") == "start"
    ]
    frases_tts = sum(1 for evento in eventos if evento.get("type") == "assistant.audio")
    recuerdos_brutos = metrics_linea.get("recuerdos_inyectados")
    recuerdos_inyectados = (
        recuerdos_brutos
        if isinstance(recuerdos_brutos, int) and not isinstance(recuerdos_brutos, bool)
        else None
    )
    modo_bruto = metrics_linea.get("modo_recuperacion")
    modo_recuperacion = modo_bruto if isinstance(modo_bruto, str) else None

    stt_ms = _numero(metrics_linea.get("stt_ms"))
    contexto_ms = _numero(metrics_linea.get("contexto_ms"))
    primer_delta_ms = _numero(metrics_linea.get("primer_delta_ms"))
    tts_ms = _numero(metrics_linea.get("tts_ms"))
    primer_audio_ms = _numero(metrics_linea.get("primer_audio_ms"))
    total_ms = _numero(metrics_linea.get("total_ms"))
    latencia_ms = (
        round(total_ms, 2)
        if total_ms is not None
        else round((turno["fin"] - turno["inicio"]) * 1000, 2)
    )
    uso = metrics_linea.get("uso")
    tokens = _tokens_de_uso(uso)
    costo = _costo_de_caso(tokens, precios, modelo_chat)

    observado = {
        "estado": estado,
        "herramientas_llamadas": herramientas_llamadas,
        "error_code": error_code,
        "frases_tts": frases_tts,
        "recuerdos_inyectados": recuerdos_inyectados,
        "modo_recuperacion": modo_recuperacion,
        "cancel_enviado": bool(turno["cancel_enviado"]),
    }
    errores = _evaluar_expectativas_latencia(caso, observado)
    error = (
        {"tipo": "proveedor", "codigo": error_code or "desconocido"}
        if estado == "fallido"
        else None
    )
    return {
        "id": str(caso.get("id", "")),
        "categoria": categoria,
        "repeticion": repeticion,
        "passed": not errores,
        "estado": estado,
        "error": error,
        "errores": errores,
        "error_code": error_code,
        "herramientas_llamadas": herramientas_llamadas,
        "frases_tts": frases_tts,
        "interrumpido": estado == "interrumpido",
        "cancel_enviado": bool(turno["cancel_enviado"]),
        "recuerdos_inyectados": recuerdos_inyectados,
        "modo_recuperacion": modo_recuperacion,
        "latencia_ms": latencia_ms,
        "stt_ms": stt_ms,
        "contexto_ms": contexto_ms,
        "primer_delta_ms": primer_delta_ms,
        "tts_ms": tts_ms,
        "primer_audio_ms": primer_audio_ms,
        "total_ms": total_ms,
        "tokens": tokens,
        "costo_usd": costo,
        "turn_metrics": metrics_resumen,
    }


CALENTAMIENTO_CASO: dict[str, Any] = {
    "id": "lat-calentamiento",
    "categoria": "sin_herramienta",
    "enunciado": "hola",
    "guion_fake": {
        "transcriptions": ["hola"],
        "chat_replies": [{"texto": "Hola, soy Vox."}],
    },
    "esperado": {"estado_turno": "completado", "herramientas": []},
}


def ejecutar_banco_latencia(
    banco: Mapping[str, Any],
    *,
    modo: str = "fake",
    semilla: int = 0,
    repeticiones: int = 1,
    max_casos: int | None = None,
    database_url: str | None = None,
    ahora: datetime | None = None,
    commit: str | None = None,
    timeout_proveedor: float = PROVIDER_TIMEOUT_SEGUNDOS,
    presupuesto_max_usd: float | None = None,
    precios: Mapping[str, Any] | None = None,
    modelo_chat: str | None = None,
    modelo_embeddings: str | None = None,
    checkpoint: Path | None = None,
) -> dict[str, Any]:
    """Ejecuta el banco ``latencia`` contra el backend real (Proveedor falso o puente Go)."""
    if modo == "opencode-go":
        return ejecutar_banco_latencia_go(
            banco,
            semilla=semilla,
            repeticiones=repeticiones,
            max_casos=max_casos,
            database_url=database_url,
            ahora=ahora,
            commit=commit,
            timeout_proveedor=timeout_proveedor,
            presupuesto_max_usd=presupuesto_max_usd,
            modelo_chat=modelo_chat,
            modelo_embeddings=modelo_embeddings,
            checkpoint=checkpoint,
        )
    if modo != "fake":
        raise ValueError(
            f"Modo no soportado para el banco latencia: '{modo}'. "
            "Modos disponibles: 'fake', 'opencode-go'"
        )
    if repeticiones < 1:
        raise ValueError("repeticiones debe ser >= 1")
    if max_casos is not None and max_casos < 1:
        raise ValueError("max_casos debe ser >= 1")
    casos_banco = banco.get("casos")
    if not isinstance(casos_banco, list):
        raise ValueError("El banco no tiene una lista 'casos'")
    seleccion = [caso for caso in casos_banco[:max_casos] if isinstance(caso, Mapping)]
    url_base_datos = database_url or os.environ.get("DATABASE_URL") or DATABASE_URL_POR_DEFECTO

    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app

    fake = FakeProvider()
    resultados_casos: list[dict[str, Any]] = []
    try:
        settings = Settings(
            database_url=url_base_datos,
            openai_base_url=fake.base_url,
            openai_api_key=None,
            provider_timeout_seconds=timeout_proveedor,
            rate_limit_ws_connections=0,
            rate_limit_turns=0,
            log_level="INFO",
        )
        application = create_app(settings)
        with TestClient(application) as client, capturar_logs_vox() as eventos_log:
            _ejecutar_caso_latencia(
                caso=CALENTAMIENTO_CASO,
                repeticion=0,
                client=client,
                fake=fake,
                eventos_log=eventos_log,
                precios=None,
                modelo_chat=None,
            )
            for caso in seleccion:
                for repeticion in range(repeticiones):
                    resultados_casos.append(
                        _ejecutar_caso_latencia(
                            caso=caso,
                            repeticion=repeticion,
                            client=client,
                            fake=fake,
                            eventos_log=eventos_log,
                            precios=precios,
                            modelo_chat=modelo_chat,
                        )
                    )
    finally:
        fake.close()

    momento = (ahora or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")
    tabla_precios: dict[str, Any] | None = None
    if precios is not None:
        tabla_precios = {
            "fecha": precios.get("fecha"),
            "fuente": precios.get("fuente"),
            "moneda": precios.get("moneda"),
            "unidad": precios.get("unidad"),
            "modelo_chat": modelo_chat,
        }
    return construir_resultado_latencia(
        banco=banco,
        modo=modo,
        semilla=semilla,
        repeticiones=repeticiones,
        max_casos=max_casos,
        casos=resultados_casos,
        fecha=momento,
        commit=commit or commit_actual(),
        condiciones=condiciones_entorno(url_base_datos),
        proveedor="fake",
        modelos=MODELOS_FAKE,
        presupuesto_max_usd=presupuesto_max_usd,
        tabla_precios=tabla_precios,
    )


# ---------------------------------------------------------------------------
# Modo real opencode-go: chat/embeddings reales via puente, audio falso local
# ---------------------------------------------------------------------------


def _transcripcion_guion(guion: Mapping[str, Any], enunciado: str) -> str:
    transcripciones = guion.get("transcriptions")
    if isinstance(transcripciones, list):
        for texto in transcripciones:
            if isinstance(texto, str):
                return texto
    return enunciado


def _modo_error_chat(guion: Mapping[str, Any]) -> str | None:
    modo = guion.get("mode")
    if isinstance(modo, str) and modo in _MODOS_ERROR_FAKE:
        return modo
    por_ruta = guion.get("mode_por_ruta")
    if isinstance(por_ruta, Mapping):
        valor = por_ruta.get("/v1/chat/completions")
        if isinstance(valor, str) and valor in _MODOS_ERROR_FAKE:
            return valor
    return None


def _ejecutar_turno_latencia_go(
    *,
    caso_id: str,
    repeticion: int,
    turno: int | None,
    guion: Mapping[str, Any],
    enunciado: str,
    perfil_id: str,
    idioma: str,
    zona_horaria: str,
    client: Any,
    puente: Any,
    eventos_log: Sequence[Mapping[str, Any]],
    cancelar_tras: str | None,
) -> dict[str, Any]:
    """Ejecuta un Turno real por WebSocket contra el Proveedor puente y captura métricas."""
    from evals import arnes, go_real

    puente.iniciar_caso(
        caso_id=caso_id,
        repeticion=repeticion,
        turno=turno,
        transcripcion=_transcripcion_guion(guion, enunciado),
        fail_embeddings=guion.get("fail_embeddings") is True,
        extraction_mode=guion.get("extraction_mode"),
        responses_mode=guion.get("responses_mode"),
        chat_mode=_modo_error_chat(guion),
        speech_seconds=float(guion.get("speech_seconds", 0.15)),
    )
    extracciones_previas = puente.contar_extracciones()
    inicio = time.perf_counter()
    eventos: list[dict[str, Any]] = []
    error_caso: dict[str, Any] | None = None
    turno_id: str | None = None
    estado_evento: str | None = None
    codigo_error_evento: str | None = None
    cancel_enviado = False
    metrics_linea: dict[str, Any] | None = None
    try:
        with client.websocket_connect("/ws/conversation") as ws:
            lector = arnes._LectorWS(ws)
            ws.send_json(
                {
                    "type": "session.init",
                    "perfil_id": perfil_id,
                    "idioma": idioma,
                    "zona_horaria": zona_horaria,
                    "conversacion_id": None,
                }
            )
            listo = lector.recibir(go_real.TIMEOUT_EVENTO_REAL_SEGUNDOS)
            if listo.get("type") != "session.ready":
                codigo = "sesion_rechazada"
                if isinstance(listo.get("error"), Mapping):
                    codigo = str(listo["error"].get("code", codigo))
                error_caso = {"tipo": "arnes", "codigo": codigo}
            else:
                ws.send_json(
                    {"type": "utterance", "mime": "audio/wav", "modo": "pulsar_para_hablar"}
                )
                ws.send_bytes(wav_minimo())
                limite = time.monotonic() + go_real.TIMEOUT_TOTAL_CASO_REAL_SEGUNDOS
                while True:
                    restante = limite - time.monotonic()
                    if restante <= 0:
                        raise TimeoutError("tiempo agotado esperando el fin del Turno")
                    evento = lector.recibir(min(go_real.TIMEOUT_EVENTO_REAL_SEGUNDOS, restante))
                    eventos.append(evento)
                    tipo = evento.get("type")
                    if tipo == "turn.accepted":
                        turno_bruto = evento.get("turno_id")
                        turno_id = str(turno_bruto) if turno_bruto is not None else None
                    elif not cancel_enviado and (
                        (tipo == "assistant.audio" and cancelar_tras == "primer_audio")
                        or (tipo == "assistant.delta" and cancelar_tras == "primer_delta")
                    ):
                        ws.send_json({"type": "cancel", "turno_id": turno_id})
                        cancel_enviado = True
                    elif tipo == "assistant.done":
                        status = evento.get("status")
                        estado_evento = status if isinstance(status, str) else None
                        break
                    elif tipo == "turn.failed":
                        codigo_error_evento = str(evento.get("code", "desconocido"))
                        estado_evento = "fallido"
                        break
                    elif tipo == "error":
                        codigo = "error_ws"
                        if isinstance(evento.get("error"), Mapping):
                            codigo = str(evento["error"].get("code", codigo))
                        error_caso = {"tipo": "arnes", "codigo": codigo}
                        break
            if turno_id is not None:
                metrics_linea = arnes._esperar_turn_metrics(
                    eventos_log,
                    turno_id,
                    timeout=go_real.TIMEOUT_TURN_METRICS_REAL_SEGUNDOS,
                )
                if metrics_linea is None and error_caso is None:
                    error_caso = {"tipo": "arnes", "codigo": "sin_turn_metrics"}
            if puente.presupuesto_agotado:
                puente.verificar_presupuesto()
            estado_metricas = (
                metrics_linea.get("estado") if isinstance(metrics_linea, Mapping) else None
            )
            if error_caso is None and estado_metricas in {"completado", "interrumpido"}:
                go_real._esperar_extraccion_go(puente, extracciones_previas)
                go_real._esperar_quiescencia_memoria_go(client, puente, {"A": perfil_id})
    except go_real.PresupuestoExcedidoError:
        raise
    except Exception as exc:
        error_caso = {
            "tipo": "arnes",
            "codigo": "excepcion",
            "detalle": f"{type(exc).__name__}: {str(exc)[:200]}",
        }
    fin = time.perf_counter()
    if puente.presupuesto_agotado:
        puente.verificar_presupuesto()
    return {
        "eventos": eventos,
        "estado_evento": estado_evento,
        "codigo_error_evento": codigo_error_evento,
        "cancel_enviado": cancel_enviado,
        "error": error_caso,
        "turno_id": turno_id,
        "metrics": metrics_linea,
        "inicio": inicio,
        "fin": fin,
    }


def _resultado_caso_error_go(
    *,
    caso: Mapping[str, Any],
    repeticion: int,
    error: Mapping[str, Any],
    duracion_ms: float,
    tokens: Mapping[str, Any],
    costo: float | None,
) -> dict[str, Any]:
    resultado = _resultado_caso_error(
        caso=caso,
        repeticion=repeticion,
        error=error,
        duracion_ms=duracion_ms,
    )
    resultado["tokens"] = dict(tokens)
    resultado["costo_usd"] = costo
    resultado["grader_literal"] = None
    resultado["criterio_grader"] = CRITERIO_LATENCIA_REAL
    return resultado


def _ejecutar_caso_latencia_go(
    *,
    caso: Mapping[str, Any],
    repeticion: int,
    client: Any,
    puente: Any,
    eventos_log: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    from evals import go_real

    perfil_id = str(uuid.uuid4())
    idioma = str(caso.get("idioma", "es"))
    zona_horaria = str(caso.get("zona_horaria", "Europe/Madrid"))
    enunciado = str(caso.get("enunciado", ""))
    guion_bruto = caso.get("guion_fake")
    guion: Mapping[str, Any] = guion_bruto if isinstance(guion_bruto, Mapping) else {}
    categoria = str(caso.get("categoria", ""))
    caso_id = str(caso.get("id", ""))
    esperado_bruto = caso.get("esperado")
    esperado: Mapping[str, Any] = esperado_bruto if isinstance(esperado_bruto, Mapping) else {}

    error_caso: dict[str, Any] | None = None
    if categoria == "memoria_con_inyeccion":
        precarga_bruta = caso.get("precarga")
        precarga: Mapping[str, Any] = precarga_bruta if isinstance(precarga_bruta, Mapping) else {}
        guion_precarga_bruto = precarga.get("guion_fake")
        guion_precarga: Mapping[str, Any] = (
            guion_precarga_bruto if isinstance(guion_precarga_bruto, Mapping) else {}
        )
        turno_precarga = _ejecutar_turno_latencia_go(
            caso_id=caso_id,
            repeticion=repeticion,
            turno=0,
            guion=guion_precarga,
            enunciado=str(precarga.get("enunciado", "recuerda que vivo en Rosario")),
            perfil_id=perfil_id,
            idioma=idioma,
            zona_horaria=zona_horaria,
            client=client,
            puente=puente,
            eventos_log=eventos_log,
            cancelar_tras=None,
        )
        metrics_precarga = turno_precarga["metrics"]
        estado_precarga = (
            metrics_precarga.get("estado")
            if isinstance(metrics_precarga, Mapping)
            else turno_precarga["estado_evento"]
        )
        if turno_precarga["error"] is not None or estado_precarga != "completado":
            error_caso = {"tipo": "arnes", "codigo": "precarga_fallida"}
        else:
            respuesta = client.get("/api/memories", headers={"X-Vox-Profile": perfil_id})
            if respuesta.status_code != 200 or not respuesta.json():
                error_caso = {"tipo": "arnes", "codigo": "precarga_sin_recuerdo"}
    if puente.presupuesto_agotado:
        puente.verificar_presupuesto()
    marca = puente.marcar()
    cancelar_tras = esperado.get("cancelar_tras")
    turno = None
    if error_caso is None:
        turno = _ejecutar_turno_latencia_go(
            caso_id=caso_id,
            repeticion=repeticion,
            turno=1,
            guion=guion,
            enunciado=enunciado,
            perfil_id=perfil_id,
            idioma=idioma,
            zona_horaria=zona_horaria,
            client=client,
            puente=puente,
            eventos_log=eventos_log,
            cancelar_tras=cancelar_tras if isinstance(cancelar_tras, str) else None,
        )
        if turno["error"] is not None:
            error_caso = dict(turno["error"])
        elif not isinstance(turno["metrics"], Mapping):
            error_caso = {"tipo": "arnes", "codigo": "sin_turn_metrics"}
    if puente.presupuesto_agotado:
        puente.verificar_presupuesto()

    llamadas = puente.llamadas_desde(marca)
    tokens = go_real.agregar_tokens(llamadas)
    costo = go_real.agregar_costo(llamadas)
    if error_caso is not None or turno is None:
        duracion = round((turno["fin"] - turno["inicio"]) * 1000, 2) if turno is not None else 0.0
        return _resultado_caso_error_go(
            caso=caso,
            repeticion=repeticion,
            error=error_caso or {"tipo": "arnes", "codigo": "desconocido"},
            duracion_ms=duracion,
            tokens=tokens,
            costo=costo,
        )

    metrics_linea = turno["metrics"]
    assert isinstance(metrics_linea, Mapping)
    metrics_resumen = _resumen_turn_metrics(metrics_linea)
    estado_bruto = metrics_linea.get("estado") or turno["estado_evento"]
    estado = estado_bruto if isinstance(estado_bruto, str) else "error"
    error_code = metrics_linea.get("error_code") or turno["codigo_error_evento"]
    if not isinstance(error_code, str):
        error_code = None
    eventos = turno["eventos"]
    herramientas_llamadas = [
        str(evento.get("tool", ""))
        for evento in eventos
        if evento.get("type") == "tool.activity" and evento.get("phase") == "start"
    ]
    frases_tts = sum(1 for evento in eventos if evento.get("type") == "assistant.audio")
    recuerdos_brutos = metrics_linea.get("recuerdos_inyectados")
    recuerdos_inyectados = (
        recuerdos_brutos
        if isinstance(recuerdos_brutos, int) and not isinstance(recuerdos_brutos, bool)
        else None
    )
    modo_bruto = metrics_linea.get("modo_recuperacion")
    modo_recuperacion = modo_bruto if isinstance(modo_bruto, str) else None

    stt_ms = _numero(metrics_linea.get("stt_ms"))
    contexto_ms = _numero(metrics_linea.get("contexto_ms"))
    primer_delta_ms = _numero(metrics_linea.get("primer_delta_ms"))
    tts_ms = _numero(metrics_linea.get("tts_ms"))
    primer_audio_ms = _numero(metrics_linea.get("primer_audio_ms"))
    total_ms = _numero(metrics_linea.get("total_ms"))
    latencia_ms = (
        round(total_ms, 2)
        if total_ms is not None
        else round((turno["fin"] - turno["inicio"]) * 1000, 2)
    )

    observado = {
        "estado": estado,
        "herramientas_llamadas": herramientas_llamadas,
        "error_code": error_code,
        "frases_tts": frases_tts,
        "recuerdos_inyectados": recuerdos_inyectados,
        "modo_recuperacion": modo_recuperacion,
        "cancel_enviado": bool(turno["cancel_enviado"]),
    }
    errores_literal = _evaluar_expectativas_latencia(caso, observado)
    errores = _evaluar_expectativas_latencia(caso, observado, real=True)
    error = (
        {"tipo": "proveedor", "codigo": error_code or "desconocido"}
        if estado == "fallido"
        else None
    )
    return {
        "id": caso_id,
        "categoria": categoria,
        "repeticion": repeticion,
        "passed": not errores,
        "estado": estado,
        "error": error,
        "errores": errores,
        "grader_literal": {
            "passed": not errores_literal,
            "errores": errores_literal,
        },
        "criterio_grader": CRITERIO_LATENCIA_REAL,
        "error_code": error_code,
        "herramientas_llamadas": herramientas_llamadas,
        "frases_tts": frases_tts,
        "interrumpido": estado == "interrumpido",
        "cancel_enviado": bool(turno["cancel_enviado"]),
        "recuerdos_inyectados": recuerdos_inyectados,
        "modo_recuperacion": modo_recuperacion,
        "latencia_ms": latencia_ms,
        "stt_ms": stt_ms,
        "contexto_ms": contexto_ms,
        "primer_delta_ms": primer_delta_ms,
        "tts_ms": tts_ms,
        "primer_audio_ms": primer_audio_ms,
        "total_ms": total_ms,
        "tokens": tokens,
        "costo_usd": costo,
        "turn_metrics": metrics_resumen,
    }


def ejecutar_banco_latencia_go(
    banco: Mapping[str, Any],
    *,
    semilla: int = 0,
    repeticiones: int = 1,
    max_casos: int | None = None,
    database_url: str | None = None,
    ahora: datetime | None = None,
    commit: str | None = None,
    timeout_proveedor: float = PROVIDER_TIMEOUT_SEGUNDOS,
    presupuesto_max_usd: float | None = None,
    modelo_chat: str | None = None,
    modelo_embeddings: str | None = None,
    checkpoint: Path | None = None,
) -> dict[str, Any]:
    """Ejecuta el banco ``latencia`` en modo real contra OpenCode Go via Proveedor puente."""
    from fastapi.testclient import TestClient

    from evals import arnes, go_real
    from tests.fake_open_meteo import FakeOpenMeteo

    if repeticiones < 1:
        raise ValueError("repeticiones debe ser >= 1")
    if max_casos is not None and max_casos < 1:
        raise ValueError("max_casos debe ser >= 1")
    casos_banco = banco.get("casos")
    if not isinstance(casos_banco, list):
        raise ValueError("El banco no tiene una lista 'casos'")
    seleccion = [caso for caso in casos_banco[:max_casos] if isinstance(caso, Mapping)]
    presupuesto, chat, embeddings = go_real._resolver_parametros_reales(
        presupuesto_max_usd=presupuesto_max_usd,
        modelo_chat=modelo_chat,
        modelo_embeddings=modelo_embeddings,
    )
    clave = go_real.leer_clave_opencode_go()
    url_base_datos = (
        database_url or os.environ.get("DATABASE_URL") or arnes.DATABASE_URL_POR_DEFECTO
    )
    modelos = go_real._modelos_go(chat, embeddings)
    puente = go_real.ProveedorPuenteGo(clave=clave, presupuesto_max_usd=presupuesto)
    open_meteo = FakeOpenMeteo()
    resultados_casos: list[dict[str, Any]] = []
    commit_resuelto = commit or arnes.commit_actual()
    momento = (ahora or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")
    condiciones = condiciones_entorno(
        url_base_datos,
        modo=go_real.MODO_GO,
        upstream_base_url=puente.upstream_base_url,
    )
    precios = go_real.cargar_precios()
    tabla_precios = {
        "fecha": precios.get("fecha"),
        "fuente": precios.get("fuente"),
        "moneda": precios.get("moneda"),
        "unidad": precios.get("unidad"),
        "modelo_chat": chat,
        "base_calculo": (
            "usage.opencode.list_cost (OpenCode Go); la tabla de precios se usa para "
            "estimar el peor costo antes de cada llamada del presupuesto"
        ),
    }

    def _armar_resultado(*, parcial: bool) -> dict[str, Any]:
        uso_proveedor = go_real.resumen_uso_proveedor(
            puente.llamadas_todas(), presupuesto_max_usd=presupuesto
        )
        datos = construir_resultado_latencia(
            banco=banco,
            modo=go_real.MODO_GO,
            semilla=semilla,
            repeticiones=repeticiones,
            max_casos=max_casos,
            casos=resultados_casos,
            fecha=momento,
            commit=commit_resuelto,
            condiciones=condiciones,
            proveedor=go_real.PROVEEDOR_GO,
            modelos=modelos,
            presupuesto_max_usd=presupuesto,
            tabla_precios=tabla_precios,
            uso_proveedor=uso_proveedor,
            configuracion_extra=go_real._config_real(
                tope_salida_tokens=go_real.TOPE_SALIDA_TOKENS_POR_DEFECTO,
                upstream_base_url=puente.upstream_base_url,
            ),
        )
        go_real._agregar_literal(
            datos,
            criterio=CRITERIO_LATENCIA_REAL,
            regla=_REGLA_LATENCIA_REAL,
        )
        if parcial:
            datos["parcial"] = True
        return datos

    try:
        settings = go_real._settings_go(
            database_url=url_base_datos,
            puente=puente,
            open_meteo=open_meteo,
            modelos=modelos,
            timeout_proveedor=max(timeout_proveedor, go_real.PROVIDER_TIMEOUT_REAL_SEGUNDOS),
        )
        from app.main import create_app

        application = create_app(settings)
        with TestClient(application) as client, arnes.capturar_logs_vox() as eventos_log:
            _ejecutar_caso_latencia_go(
                caso=CALENTAMIENTO_CASO,
                repeticion=0,
                client=client,
                puente=puente,
                eventos_log=eventos_log,
            )
            for caso in seleccion:
                for repeticion in range(repeticiones):
                    resultados_casos.append(
                        _ejecutar_caso_latencia_go(
                            caso=caso,
                            repeticion=repeticion,
                            client=client,
                            puente=puente,
                            eventos_log=eventos_log,
                        )
                    )
                    puente.verificar_presupuesto()
                    go_real._escribir_checkpoint(checkpoint, _armar_resultado(parcial=True))
    finally:
        puente.close()
        open_meteo.close()

    return _armar_resultado(parcial=False)
