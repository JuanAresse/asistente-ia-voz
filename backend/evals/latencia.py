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

import hashlib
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
from typing import Any
from urllib.parse import urlsplit

from evals.arnes import (
    CLAVE_FICTICIA,
    DATABASE_URL_POR_DEFECTO,
    MODOS_DISPONIBLES,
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


def _es_entero(valor: object) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool)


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
        return any(isinstance(valor, str) and valor in _MODOS_ERROR_FAKE for valor in por_ruta.values())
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
) -> list[tuple[str, Mapping[str, Any]]]:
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
        prefijo = f"{nombre}: caso '{caso_id}'" if isinstance(caso_id, str) else f"{nombre}: casos[{indice}]"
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
        guion_valido: Mapping[str, Any] = guion if isinstance(guion, dict) else {}
        llamadas = _validar_chat_replies(guion_valido, prefijo=prefijo, errores=errores)
        nombres_guion = [nombre_llamada for nombre_llamada, _ in llamadas]

        esperado = caso.get("esperado")
        if not isinstance(esperado, dict):
            continue
        desconocidas_esperado = sorted(set(esperado) - _CLAVES_ESPERADO)
        if desconocidas_esperado:
            errores.append(
                f"{prefijo}: esperado tiene claves desconocidas {desconocidas_esperado}"
            )
        estado = esperado.get("estado_turno")
        if estado not in ESTADOS_TURNO:
            errores.append(f"{prefijo}: esperado.estado_turno debe ser uno de {list(ESTADOS_TURNO)}")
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
        if estado == "fallido" and not (
            isinstance(codigo_error, str) and codigo_error.strip()
        ):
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
                errores.append(f"{prefijo}: una_herramienta debe esperar exactamente una Herramienta")
        elif categoria == "varias_frases_tts":
            if estado != "completado":
                errores.append(f"{prefijo}: varias_frases_tts debe esperar estado completado")
            frases = esperado.get("frases_tts")
            if not _es_entero(frases) or frases < 3:
                errores.append(f"{prefijo}: varias_frases_tts exige esperado.frases_tts >= 3")
            reply = _reply_principal(guion_valido)
            if reply is not None and _contar_frases(_texto_reply(reply)) < 3:
                errores.append(
                    f"{prefijo}: varias_frases_tts necesita al menos 3 frases en la respuesta guionizada"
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

    faltantes = [categoria for categoria in CATEGORIAS_LATENCIA if categoria not in categorias_vistas]
    if faltantes:
        errores.append(f"{nombre}: faltan escenarios de las categorías {faltantes}")
    duplicadas = sorted(
        categoria
        for categoria, conteo in Counter(categorias_vistas).items()
        if conteo > 1
    )
    if duplicadas:
        errores.append(f"{nombre}: categorías duplicadas en el banco latencia: {duplicadas}")
    return errores
