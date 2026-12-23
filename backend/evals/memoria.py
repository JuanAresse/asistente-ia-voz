"""Banco ``memoria`` de Vox: validación offline, grader determinista y arnés.

El banco cubre el ciclo de vida del **Recuerdo** (guardar explícito y automático,
actualizar preferencia, contradecir, olvidar), el aislamiento entre **Perfiles** y el
fallback sin embeddings. Cada escenario tiene entre 1 y 3 pasos/Turnos guionizados
para el **Proveedor falso**; las expectativas se verifican contra la API REST
``/api/memories``, los eventos WebSocket, el prompt recibido por el Proveedor falso y
``turn_metrics``.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.recuerdos import coincidencia_textual, normalizar_contenido
from app.main import create_app
from evals.arnes import (
    DATABASE_URL_POR_DEFECTO,
    MODOS_DISPONIBLES,
    PROVIDER_TIMEOUT_SEGUNDOS,
    TIMEOUT_EVENTO_SEGUNDOS,
    TIMEOUT_TOTAL_CASO_SEGUNDOS,
    _config_proveedor,
    _contar_extracciones,
    _esperar_turn_metrics,
    _herramientas_observadas,
    _LectorWS,
    _peticiones_chat_stream,
    _preparar_fake,
    _resumen_turn_metrics,
    capturar_logs_vox,
    commit_actual,
    wav_minimo,
)
from evals.grader import HerramientaObservada
from evals.resultados import (
    MODELOS_FAKE,
    condiciones_entorno,
    construir_resultado_memoria,
)
from tests.fake_provider import FakeProvider

CATEGORIAS_MEMORIA: dict[str, int] = {
    "guardar_explicito": 4,
    "guardar_automatico": 5,
    "actualizar_preferencia": 5,
    "contradecir": 4,
    "olvidar": 4,
    "aislar_perfiles": 4,
    "fallback_sin_embeddings": 4,
}
TOTAL_CASOS_MEMORIA = 30
MAX_PASOS_MEMORIA = 3
PERFILES_VALIDOS: tuple[str, ...] = ("A", "B")
MODOS_RECUPERACION: tuple[str, ...] = ("vectorial", "fallback", "ninguna")
_ACCIONES_MEMORIA: tuple[str, ...] = ("guardar", "actualizar", "olvidar")
_CLAVES_PASO = frozenset({"perfil", "enunciado", "guion_fake", "notas"})
_CLAVES_ESPERADO = frozenset({"turnos", "recuerdos", "prompt", "metricas"})
_CLAVES_TURNO_ESPERADO = frozenset({"estado", "herramientas"})
_CLAVES_RECUERDO_ESPERADO = frozenset(
    {"exactos", "cantidad", "contiene", "no_contiene", "criticos"}
)
_CLAVES_PROMPT = frozenset({"turno", "perfil", "contiene", "no_contiene"})
_CLAVES_METRICA = frozenset({"turno", "perfil", "modo_recuperacion", "recuerdos_inyectados"})
_CLAVES_OPERACION = frozenset({"accion", "contenido", "id", "contenido_anterior", "critico"})
_CLAVES_HERRAMIENTA_ESPERADA = frozenset({"nombre", "argumentos", "resultado"})


TIMEOUT_EXTRACCION_MEMORIA_SEGUNDOS = 3.0
TIMEOUT_QUIESCENCIA_SEGUNDOS = 3.0
INTERVALO_SONDEO_SEGUNDOS = 0.02


# ---------------------------------------------------------------------------
# Utilidades de validación offline
# ---------------------------------------------------------------------------


def _es_entero(valor: object) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool)


def _es_entero_no_negativo(valor: object) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool) and valor >= 0


def _es_lista_textos(valor: object, *, permitir_vacia: bool = False) -> bool:
    if not isinstance(valor, list):
        return False
    if not valor and not permitir_vacia:
        return False
    return all(isinstance(elemento, str) and bool(elemento.strip()) for elemento in valor)


def _recoger_textos(valor: object, destino: list[str]) -> None:
    if isinstance(valor, str):
        destino.append(valor)
    elif isinstance(valor, Mapping):
        for elemento in valor.values():
            _recoger_textos(elemento, destino)
    elif isinstance(valor, list):
        for elemento in valor:
            _recoger_textos(elemento, destino)


def _normalizar_lista(textos: Sequence[str]) -> list[str]:
    return [normalizar_contenido(texto) for texto in textos]


def _contenidos_escritos(pasos: Sequence[object]) -> list[str]:
    """Contenidos que el guion escribe en la Memoria (Herramienta recuerdo o extracción)."""
    textos: list[str] = []
    for paso in pasos:
        if not isinstance(paso, Mapping):
            continue
        guion = paso.get("guion_fake")
        if not isinstance(guion, Mapping):
            continue
        replies = guion.get("chat_replies")
        if isinstance(replies, list):
            for reply in replies:
                if not isinstance(reply, Mapping):
                    continue
                tool_calls = reply.get("tool_calls")
                if not isinstance(tool_calls, list):
                    continue
                for llamada in tool_calls:
                    if not isinstance(llamada, Mapping) or llamada.get("name") != "recuerdo":
                        continue
                    argumentos = llamada.get("arguments")
                    if isinstance(argumentos, str):
                        try:
                            argumentos = json.loads(argumentos)
                        except json.JSONDecodeError:
                            argumentos = None
                    if isinstance(argumentos, Mapping):
                        contenido = argumentos.get("contenido")
                        if isinstance(contenido, str) and contenido.strip():
                            textos.append(contenido)
        extractions = guion.get("extraction_replies")
        if isinstance(extractions, list):
            for elemento in extractions:
                if not isinstance(elemento, Mapping):
                    continue
                operaciones = elemento.get("operaciones")
                if not isinstance(operaciones, list):
                    continue
                for operacion in operaciones:
                    if not isinstance(operacion, Mapping):
                        continue
                    for clave in ("contenido", "contenido_anterior"):
                        contenido = operacion.get(clave)
                        if isinstance(contenido, str) and contenido.strip():
                            textos.append(contenido)
    return textos


def _validar_operacion_memoria(operacion: object, *, ubicacion: str, errores: list[str]) -> None:
    if not isinstance(operacion, Mapping):
        errores.append(f"{ubicacion}: cada operación debe ser un objeto JSON")
        return
    desconocidas = sorted(set(operacion) - _CLAVES_OPERACION)
    if desconocidas:
        errores.append(f"{ubicacion}: claves desconocidas {desconocidas}")
    accion = operacion.get("accion")
    if accion not in _ACCIONES_MEMORIA:
        errores.append(
            f"{ubicacion}: 'accion' debe ser una de {list(_ACCIONES_MEMORIA)}, observado {accion!r}"
        )
    contenido = operacion.get("contenido")
    anterior = operacion.get("contenido_anterior")
    for clave, valor in (("contenido", contenido), ("contenido_anterior", anterior)):
        if valor is not None and (not isinstance(valor, str) or not valor.strip()):
            errores.append(f"{ubicacion}: '{clave}' debe ser texto no vacío o null")
    critico = operacion.get("critico")
    if critico is not None and not isinstance(critico, bool):
        errores.append(f"{ubicacion}: 'critico' debe ser booleano o null")
    if operacion.get("id") is not None:
        errores.append(
            f"{ubicacion}: 'id' debe ser null en el banco "
            "(los ids se generan en tiempo de ejecución)"
        )
    if accion in {"guardar", "actualizar"} and not (
        isinstance(contenido, str) and contenido.strip()
    ):
        errores.append(f"{ubicacion}: accion '{accion}' necesita 'contenido' no vacío")
    if accion == "olvidar" and not (
        (isinstance(contenido, str) and contenido.strip())
        or (isinstance(anterior, str) and anterior.strip())
    ):
        errores.append(
            f"{ubicacion}: accion 'olvidar' necesita 'contenido' o 'contenido_anterior' no vacío"
        )


def _validar_extraction_replies(
    guion: Mapping[str, Any], *, prefijo: str, errores: list[str]
) -> tuple[list[dict[str, Any]], bool]:
    """Valida `extraction_replies`; devuelve operaciones válidas y si hay salida cruda."""
    replies = guion.get("extraction_replies")
    if replies is None:
        return [], False
    if not isinstance(replies, list):
        errores.append(f"{prefijo}: guion_fake.extraction_replies debe ser una lista")
        return [], False
    operaciones_validas: list[dict[str, Any]] = []
    hay_cadena_cruda = False
    for indice, elemento in enumerate(replies):
        ubicacion = f"{prefijo}: guion_fake.extraction_replies[{indice}]"
        if isinstance(elemento, str):
            if not elemento.strip():
                errores.append(f"{ubicacion}: la salida cruda de extracción no puede estar vacía")
            hay_cadena_cruda = True
            continue
        if not isinstance(elemento, Mapping):
            errores.append(f"{ubicacion}: debe ser un objeto JSON o una cadena cruda")
            continue
        desconocidas = sorted(set(elemento) - {"operaciones"})
        if desconocidas:
            errores.append(f"{ubicacion}: claves desconocidas {desconocidas}")
        operaciones = elemento.get("operaciones")
        if not isinstance(operaciones, list):
            errores.append(f"{ubicacion}: 'operaciones' debe ser una lista")
            continue
        for indice_op, operacion in enumerate(operaciones):
            _validar_operacion_memoria(
                operacion,
                ubicacion=f"{ubicacion}.operaciones[{indice_op}]",
                errores=errores,
            )
            if isinstance(operacion, Mapping):
                operaciones_validas.append(dict(operacion))
    return operaciones_validas, hay_cadena_cruda


def _validar_esperado_herramientas_paso(
    esperado_turno: Mapping[str, Any],
    *,
    prefijo: str,
    llamadas_guion: Sequence[tuple[str, Mapping[str, Any]]],
    errores: list[str],
) -> None:
    from evals import esquema as _esquema

    herramientas = esperado_turno.get("herramientas")
    if not isinstance(herramientas, list):
        errores.append(f"{prefijo}: esperado.turnos[].herramientas debe ser una lista")
        herramientas = []
    validas: list[Mapping[str, Any]] = []
    for indice, herramienta in enumerate(herramientas):
        ubicacion = f"{prefijo}: esperado.turnos[].herramientas[{indice}]"
        if not isinstance(herramienta, Mapping):
            errores.append(f"{ubicacion}: cada Herramienta esperada debe ser un objeto")
            continue
        validas.append(herramienta)
        desconocidas = sorted(set(herramienta) - _CLAVES_HERRAMIENTA_ESPERADA)
        if desconocidas:
            errores.append(f"{ubicacion}: claves desconocidas {desconocidas}")
        nombre = herramienta.get("nombre")
        if not isinstance(nombre, str) or not nombre.strip():
            errores.append(f"{ubicacion}: falta 'nombre'")
        elif nombre not in _esquema.HERRAMIENTAS_REGISTRO:
            errores.append(f"{ubicacion}: herramienta esperada '{nombre}' no existe en el registro")
        if "argumentos" in herramienta and not isinstance(herramienta["argumentos"], Mapping):
            errores.append(f"{ubicacion}: 'argumentos' debe ser un objeto JSON")
        resultado = herramienta.get("resultado")
        if resultado is not None:
            if not isinstance(resultado, Mapping) or not isinstance(resultado.get("ok"), bool):
                errores.append(f"{ubicacion}: 'resultado' debe ser un objeto con 'ok' booleano")
            elif resultado["ok"] is False:
                codigo = resultado.get("error")
                if not isinstance(codigo, str) or not codigo.strip():
                    errores.append(
                        f"{ubicacion}: 'resultado' con ok=false debe indicar 'error' (código)"
                    )
            elif "error" in resultado:
                errores.append(f"{ubicacion}: 'resultado' con ok=true no debe indicar 'error'")

    nombres_esperados = [
        herramienta.get("nombre")
        for herramienta in validas
        if isinstance(herramienta.get("nombre"), str)
    ]
    nombres_guion = [nombre for nombre, _ in llamadas_guion]
    if len(validas) != len(llamadas_guion) or nombres_esperados != nombres_guion:
        errores.append(
            f"{prefijo}: las Herramientas esperadas {nombres_esperados} no coinciden con "
            f"las del guion_fake {nombres_guion}"
        )
        return
    for herramienta, (_, argumentos_guion) in zip(validas, llamadas_guion, strict=True):
        pistas = herramienta.get("argumentos")
        if not isinstance(pistas, Mapping):
            continue
        for clave, valor in pistas.items():
            if argumentos_guion.get(clave) != valor:
                errores.append(
                    f"{prefijo}: las pistas de argumentos de "
                    f"'{herramienta.get('nombre')}' no coinciden con el guion_fake en '{clave}'"
                )


def _validar_recuerdos_esperados(
    recuerdos: object,
    *,
    prefijo: str,
    perfiles_usados: set[str],
    escritos_norm: Sequence[str],
    pasos_norm: str,
    errores: list[str],
) -> None:
    if not isinstance(recuerdos, Mapping) or not recuerdos:
        errores.append(f"{prefijo}: esperado.recuerdos debe ser un objeto no vacío")
        return
    claves = {str(clave) for clave in recuerdos}
    if claves != perfiles_usados:
        errores.append(
            f"{prefijo}: esperado.recuerdos debe tener exactamente los perfiles usados en "
            f"los pasos ({sorted(perfiles_usados)}), observado {sorted(claves)}"
        )
    for perfil, expectativa in recuerdos.items():
        ubicacion = f"{prefijo}: esperado.recuerdos['{perfil}']"
        if not isinstance(expectativa, Mapping) or not expectativa:
            errores.append(f"{ubicacion}: debe ser un objeto no vacío")
            continue
        desconocidas = sorted(set(expectativa) - _CLAVES_RECUERDO_ESPERADO)
        if desconocidas:
            errores.append(f"{ubicacion}: claves desconocidas {desconocidas}")
        exactos = expectativa.get("exactos")
        if "exactos" in expectativa:
            if not isinstance(exactos, list) or not _es_lista_textos(exactos, permitir_vacia=True):
                errores.append(f"{ubicacion}: 'exactos' debe ser una lista de textos no vacíos")
            else:
                textos_exactos = [str(elemento) for elemento in exactos]
                normalizados = _normalizar_lista(textos_exactos)
                if len(normalizados) != len(set(normalizados)):
                    errores.append(f"{ubicacion}: 'exactos' tiene contenidos duplicados")
                for texto, normalizado in zip(textos_exactos, normalizados, strict=True):
                    if normalizado not in escritos_norm:
                        errores.append(
                            f"{ubicacion}: el contenido exacto '{texto}' no aparece en el guion"
                        )
        cantidad = expectativa.get("cantidad")
        if "cantidad" in expectativa:
            if not _es_entero_no_negativo(cantidad):
                errores.append(f"{ubicacion}: 'cantidad' debe ser un entero >= 0")
            elif (
                isinstance(exactos, list)
                and _es_lista_textos(exactos, permitir_vacia=True)
                and cantidad != len(exactos)
            ):
                errores.append(
                    f"{ubicacion}: 'cantidad' ({cantidad}) no coincide con 'exactos' "
                    f"({len(exactos)})"
                )
        for campo in ("contiene", "no_contiene"):
            if campo not in expectativa:
                continue
            fragmentos = expectativa[campo]
            if not _es_lista_textos(fragmentos):
                errores.append(
                    f"{ubicacion}: '{campo}' debe ser una lista no vacía de textos no vacíos"
                )
                continue
            for fragmento in fragmentos:
                normalizado = normalizar_contenido(fragmento)
                if campo == "contiene":
                    if not any(normalizado in escrito for escrito in escritos_norm):
                        errores.append(
                            f"{ubicacion}: '{fragmento}' en 'contiene' no aparece en el guion"
                        )
                else:
                    if normalizado not in pasos_norm:
                        errores.append(
                            f"{ubicacion}: '{fragmento}' en 'no_contiene' no aparece en el guion"
                        )
                    if isinstance(exactos, list):
                        for exacto in exactos:
                            if isinstance(exacto, str) and normalizado in normalizar_contenido(
                                exacto
                            ):
                                errores.append(
                                    f"{ubicacion}: '{fragmento}' en 'no_contiene' choca con "
                                    f"el contenido exacto '{exacto}'"
                                )
        criticos = expectativa.get("criticos")
        if "criticos" in expectativa:
            if not isinstance(criticos, list) or not criticos:
                errores.append(f"{ubicacion}: 'criticos' debe ser una lista no vacía")
            else:
                for indice, critico in enumerate(criticos):
                    sub = f"{ubicacion}.criticos[{indice}]"
                    if not isinstance(critico, Mapping):
                        errores.append(f"{sub}: debe ser un objeto")
                        continue
                    claves_extra = sorted(set(critico) - {"contiene", "critico"})
                    if claves_extra:
                        errores.append(f"{sub}: claves desconocidas {claves_extra}")
                    fragmento = critico.get("contiene")
                    if not isinstance(fragmento, str) or not fragmento.strip():
                        errores.append(f"{sub}: falta 'contiene' no vacío")
                    elif not any(
                        normalizar_contenido(fragmento) in escrito for escrito in escritos_norm
                    ):
                        errores.append(f"{sub}: '{fragmento}' no aparece en el guion")
                    if not isinstance(critico.get("critico"), bool):
                        errores.append(f"{sub}: 'critico' debe ser booleano")
        if not any(
            clave in expectativa
            for clave in ("exactos", "cantidad", "contiene", "no_contiene", "criticos")
        ):
            errores.append(f"{ubicacion}: la expectativa de Recuerdos está vacía")


def _validar_prompt_y_metricas(
    esperado: Mapping[str, Any],
    *,
    prefijo: str,
    perfiles_por_turno: Sequence[str],
    escritos_norm: Sequence[str],
    pasos_norm: str,
    errores: list[str],
) -> None:
    prompts = esperado.get("prompt")
    metricas = esperado.get("metricas")
    prompts_validos: list[tuple[int, bool]] = []
    if not isinstance(prompts, list) or not prompts:
        errores.append(f"{prefijo}: esperado.prompt debe ser una lista no vacía")
    else:
        for indice, item in enumerate(prompts):
            ubicacion = f"{prefijo}: esperado.prompt[{indice}]"
            if not isinstance(item, Mapping):
                errores.append(f"{ubicacion}: debe ser un objeto")
                continue
            desconocidas = sorted(set(item) - _CLAVES_PROMPT)
            if desconocidas:
                errores.append(f"{ubicacion}: claves desconocidas {desconocidas}")
            turno = item.get("turno")
            if (
                isinstance(turno, int)
                and not isinstance(turno, bool)
                and 0 <= turno < len(perfiles_por_turno)
            ):
                turno_valido: int | None = turno
            else:
                maximo_turno = len(perfiles_por_turno) - 1
                errores.append(f"{ubicacion}: 'turno' debe ser un entero entre 0 y {maximo_turno}")
                turno_valido = None
            turno = turno_valido
            perfil = item.get("perfil")
            if not isinstance(perfil, str) or perfil not in PERFILES_VALIDOS:
                errores.append(f"{ubicacion}: 'perfil' debe ser 'A' o 'B'")
            elif turno is not None and perfil != perfiles_por_turno[turno]:
                errores.append(
                    f"{ubicacion}: 'perfil' ({perfil}) no coincide con el del paso {turno} "
                    f"({perfiles_por_turno[turno]})"
                )
            if "contiene" not in item and "no_contiene" not in item:
                errores.append(f"{ubicacion}: debe indicar 'contiene' o 'no_contiene'")
            tiene_contiene = False
            for campo in ("contiene", "no_contiene"):
                if campo not in item:
                    continue
                fragmentos = item[campo]
                if not _es_lista_textos(fragmentos):
                    errores.append(
                        f"{ubicacion}: '{campo}' debe ser una lista no vacía de textos no vacíos"
                    )
                    continue
                for fragmento in fragmentos:
                    normalizado = normalizar_contenido(fragmento)
                    if campo == "contiene":
                        tiene_contiene = True
                        if not any(normalizado in escrito for escrito in escritos_norm):
                            errores.append(
                                f"{ubicacion}: '{fragmento}' en 'contiene' no aparece en el guion"
                            )
                    elif normalizado not in pasos_norm:
                        errores.append(
                            f"{ubicacion}: '{fragmento}' en 'no_contiene' no aparece en el guion"
                        )
            if turno is not None:
                prompts_validos.append((turno, tiene_contiene))

    if not isinstance(metricas, list) or not metricas:
        errores.append(f"{prefijo}: esperado.metricas debe ser una lista no vacía")
        return
    for indice, item in enumerate(metricas):
        ubicacion = f"{prefijo}: esperado.metricas[{indice}]"
        if not isinstance(item, Mapping):
            errores.append(f"{ubicacion}: debe ser un objeto")
            continue
        desconocidas = sorted(set(item) - _CLAVES_METRICA)
        if desconocidas:
            errores.append(f"{ubicacion}: claves desconocidas {desconocidas}")
        turno = item.get("turno")
        if (
            isinstance(turno, int)
            and not isinstance(turno, bool)
            and 0 <= turno < len(perfiles_por_turno)
        ):
            turno_valido = turno
        else:
            errores.append(
                f"{ubicacion}: 'turno' debe ser un entero entre 0 y {len(perfiles_por_turno) - 1}"
            )
            turno_valido = None
        turno = turno_valido
        perfil = item.get("perfil")
        if not isinstance(perfil, str) or perfil not in PERFILES_VALIDOS:
            errores.append(f"{ubicacion}: 'perfil' debe ser 'A' o 'B'")
        elif turno is not None and perfil != perfiles_por_turno[turno]:
            errores.append(
                f"{ubicacion}: 'perfil' ({perfil}) no coincide con el del paso {turno} "
                f"({perfiles_por_turno[turno]})"
            )
        if "modo_recuperacion" not in item and "recuerdos_inyectados" not in item:
            errores.append(
                f"{ubicacion}: debe indicar 'modo_recuperacion' o 'recuerdos_inyectados'"
            )
        modo = item.get("modo_recuperacion")
        if "modo_recuperacion" in item and modo not in MODOS_RECUPERACION:
            errores.append(
                f"{ubicacion}: 'modo_recuperacion' debe ser uno de {list(MODOS_RECUPERACION)}"
            )
        inyectados = item.get("recuerdos_inyectados")
        if "recuerdos_inyectados" in item:
            if not _es_entero_no_negativo(inyectados):
                errores.append(f"{ubicacion}: 'recuerdos_inyectados' debe ser un entero >= 0")
            elif inyectados == 0 and modo == "vectorial":
                errores.append(
                    f"{ubicacion}: 'modo_recuperacion' vectorial con 0 Recuerdos es incoherente"
                )
        if inyectados == 0 and turno is not None:
            for turno_prompt, tiene_contiene in prompts_validos:
                if turno_prompt == turno and tiene_contiene:
                    errores.append(
                        f"{ubicacion}: espera 0 Recuerdos inyectados pero esperado.prompt "
                        f"exige contenido en el paso {turno}"
                    )


def _tiene_resultado(
    resumen: Mapping[str, Any], *, accion: str, ok: bool, error: str | None = None
) -> bool:
    for turno in resumen.get("turnos_herramientas", []):
        for herramienta in turno:
            argumentos = herramienta.get("argumentos")
            resultado = herramienta.get("resultado")
            if not isinstance(argumentos, Mapping) or not isinstance(resultado, Mapping):
                continue
            if argumentos.get("accion") != accion:
                continue
            if resultado.get("ok") is not ok:
                continue
            if error is not None and resultado.get("error") != error:
                continue
            return True
    return False


def validar_banco_memoria(datos: Mapping[str, Any], *, nombre: str = "memoria.json") -> list[str]:
    """Valida el esquema específico del banco ``memoria`` (además del genérico v1)."""
    from evals import esquema as _esquema

    errores: list[str] = []
    casos = datos.get("casos")
    if not isinstance(casos, list):
        return [f"{nombre}: 'casos' debe ser una lista no vacía"]

    resumenes: list[dict[str, Any]] = []
    for indice, caso in enumerate(casos):
        if not isinstance(caso, Mapping):
            continue
        id_caso = caso.get("id")
        prefijo = (
            f"{nombre}: caso '{id_caso}'"
            if isinstance(id_caso, str) and id_caso
            else f"{nombre}: casos[{indice}]"
        )
        categoria = caso.get("categoria")
        if "pasos" not in caso:
            errores.append(f"{prefijo}: falta 'pasos'")
        pasos = caso.get("pasos")
        if not isinstance(pasos, list) or not (1 <= len(pasos) <= MAX_PASOS_MEMORIA):
            errores.append(
                f"{prefijo}: 'pasos' debe ser una lista de entre 1 y {MAX_PASOS_MEMORIA} Turnos"
            )
            if not isinstance(pasos, list):
                pasos = []

        perfiles_usados: set[str] = set()
        perfiles_por_turno: list[str] = []
        llamadas_por_paso: list[list[tuple[str, dict[str, Any]]]] = []
        ops_por_paso: list[list[dict[str, Any]]] = []
        embeds_off_por_paso: list[bool] = []
        fail_embeddings_por_paso: list[bool] = []
        extraction_mode_por_paso: list[str | None] = []
        hay_cadena_cruda = False
        embedding_map_por_paso: list[bool] = []
        for indice_paso, paso in enumerate(pasos):
            ubicacion = f"{prefijo}: pasos[{indice_paso}]"
            if not isinstance(paso, Mapping):
                errores.append(f"{ubicacion}: debe ser un objeto JSON")
                perfiles_por_turno.append("?")
                llamadas_por_paso.append([])
                ops_por_paso.append([])
                embeds_off_por_paso.append(False)
                fail_embeddings_por_paso.append(False)
                extraction_mode_por_paso.append(None)
                embedding_map_por_paso.append(False)
                continue
            desconocidas = sorted(set(paso) - _CLAVES_PASO)
            if desconocidas:
                errores.append(f"{ubicacion}: claves desconocidas {desconocidas}")
            perfil = paso.get("perfil")
            if not isinstance(perfil, str) or perfil not in PERFILES_VALIDOS:
                errores.append(f"{ubicacion}: 'perfil' debe ser uno de {list(PERFILES_VALIDOS)}")
                perfiles_por_turno.append("?")
            else:
                perfiles_usados.add(perfil)
                perfiles_por_turno.append(perfil)
            enunciado = paso.get("enunciado")
            if not isinstance(enunciado, str) or not enunciado.strip():
                errores.append(f"{ubicacion}: 'enunciado' debe ser texto no vacío")
            guion = paso.get("guion_fake")
            llamadas: list[tuple[str, dict[str, Any]]] = []
            ops: list[dict[str, Any]] = []
            if not isinstance(guion, Mapping) or not guion:
                errores.append(f"{ubicacion}: falta guion_fake para modo fake")
                guion = None
            else:
                prefijo_guion = f"{ubicacion}"
                _esquema._validar_guion_generico(
                    dict(guion), prefijo=prefijo_guion, errores=errores
                )
                llamadas = _esquema._validar_chat_replies(
                    dict(guion), prefijo=prefijo_guion, errores=errores
                )
                ops, invalida = _validar_extraction_replies(
                    guion, prefijo=prefijo_guion, errores=errores
                )
                hay_cadena_cruda = hay_cadena_cruda or invalida
            llamadas_por_paso.append(llamadas)
            ops_por_paso.append(ops)
            proveedor = guion.get("proveedor") if isinstance(guion, Mapping) else None
            caps = (
                proveedor.get("capacidades_declaradas") if isinstance(proveedor, Mapping) else None
            )
            embeds_off_por_paso.append(
                isinstance(caps, Mapping) and caps.get("embeddings") is False
            )
            fail_embeddings_por_paso.append(
                isinstance(guion, Mapping) and guion.get("fail_embeddings") is True
            )
            extraction_mode_bruto = (
                guion.get("extraction_mode") if isinstance(guion, Mapping) else None
            )
            extraction_mode_por_paso.append(
                extraction_mode_bruto if isinstance(extraction_mode_bruto, str) else None
            )
            embedding_map_bruto = guion.get("embedding_map") if isinstance(guion, Mapping) else None
            embedding_map_por_paso.append(
                isinstance(embedding_map_bruto, Mapping) and bool(embedding_map_bruto)
            )

        esperado = caso.get("esperado")
        if not isinstance(esperado, Mapping) or not esperado:
            errores.append(f"{prefijo}: esperado no puede estar vacío")
            esperado = {}
        else:
            desconocidas = sorted(set(esperado) - _CLAVES_ESPERADO)
            if desconocidas:
                errores.append(f"{prefijo}: esperado tiene claves desconocidas {desconocidas}")
            for requerida in ("turnos", "recuerdos", "prompt", "metricas"):
                if requerida not in esperado:
                    errores.append(f"{prefijo}: esperado debe incluir '{requerida}'")

        turnos_esperados = esperado.get("turnos")
        turnos_resumen: list[list[Mapping[str, Any]]] = []
        if not isinstance(turnos_esperados, list):
            errores.append(f"{prefijo}: esperado.turnos debe ser una lista")
            turnos_esperados = []
        elif len(turnos_esperados) != len(pasos):
            errores.append(
                f"{prefijo}: esperado.turnos debe tener {len(pasos)} entradas (una por paso) "
                f"y tiene {len(turnos_esperados)}"
            )
        for indice_turno, turno_esperado in enumerate(turnos_esperados):
            ubicacion = f"{prefijo}: esperado.turnos[{indice_turno}]"
            if not isinstance(turno_esperado, Mapping):
                errores.append(f"{ubicacion}: debe ser un objeto")
                turnos_resumen.append([])
                continue
            desconocidas = sorted(set(turno_esperado) - _CLAVES_TURNO_ESPERADO)
            if desconocidas:
                errores.append(f"{ubicacion}: claves desconocidas {desconocidas}")
            estado = turno_esperado.get("estado", "completado")
            if estado not in _esquema.ESTADOS_TURNO:
                errores.append(
                    f"{ubicacion}: 'estado' debe ser uno de {list(_esquema.ESTADOS_TURNO)}"
                )
            if "herramientas" not in turno_esperado:
                errores.append(f"{ubicacion}: falta 'herramientas'")
            llamadas = (
                llamadas_por_paso[indice_turno] if indice_turno < len(llamadas_por_paso) else []
            )
            _validar_esperado_herramientas_paso(
                turno_esperado,
                prefijo=ubicacion,
                llamadas_guion=llamadas,
                errores=errores,
            )
            herramientas = turno_esperado.get("herramientas")
            if isinstance(herramientas, list):
                turnos_resumen.append([h for h in herramientas if isinstance(h, Mapping)])

        pasos_norm = normalizar_contenido("\n".join(_textos_pasos(pasos)))
        escritos = _contenidos_escritos(pasos)
        escritos_norm = _normalizar_lista(escritos)

        if "recuerdos" in esperado:
            _validar_recuerdos_esperados(
                esperado.get("recuerdos"),
                prefijo=prefijo,
                perfiles_usados=perfiles_usados,
                escritos_norm=escritos_norm,
                pasos_norm=pasos_norm,
                errores=errores,
            )
        if "prompt" in esperado or "metricas" in esperado:
            _validar_prompt_y_metricas(
                esperado,
                prefijo=prefijo,
                perfiles_por_turno=perfiles_por_turno,
                escritos_norm=escritos_norm,
                pasos_norm=pasos_norm,
                errores=errores,
            )

        recuerdos_esperados = esperado.get("recuerdos")
        prompts = esperado.get("prompt")
        metricas = esperado.get("metricas")
        resumenes.append(
            {
                "id": id_caso if isinstance(id_caso, str) else f"casos[{indice}]",
                "categoria": categoria if isinstance(categoria, str) else "",
                "pasos_n": len(pasos),
                "perfiles_usados": perfiles_usados,
                "perfiles_por_turno": perfiles_por_turno,
                "recuerdos": recuerdos_esperados
                if isinstance(recuerdos_esperados, Mapping)
                else {},
                "prompts": prompts if isinstance(prompts, list) else [],
                "metricas": metricas if isinstance(metricas, list) else [],
                "llamadas_por_paso": llamadas_por_paso,
                "ops_por_paso": ops_por_paso,
                "embeds_off_por_paso": embeds_off_por_paso,
                "fail_embeddings_por_paso": fail_embeddings_por_paso,
                "extraction_mode_por_paso": extraction_mode_por_paso,
                "hay_cadena_cruda": hay_cadena_cruda,
                "embedding_map_por_paso": embedding_map_por_paso,
                "turnos_herramientas": turnos_resumen,
            }
        )

    # Conteos globales y por categoría.
    if len(casos) != TOTAL_CASOS_MEMORIA:
        errores.append(
            f"{nombre}: el banco memoria debe tener exactamente {TOTAL_CASOS_MEMORIA} casos "
            f"y tiene {len(casos)}"
        )
    conteos = Counter(resumen["categoria"] for resumen in resumenes)
    for categoria, esperados in CATEGORIAS_MEMORIA.items():
        if conteos.get(categoria, 0) != esperados:
            errores.append(
                f"{nombre}: categoría '{categoria}': se esperan {esperados} casos y hay "
                f"{conteos.get(categoria, 0)}"
            )
    for categoria in sorted(set(conteos) - set(CATEGORIAS_MEMORIA)):
        errores.append(f"{nombre}: categoría desconocida '{categoria}'")

    # Reglas por categoría y de perfil.
    for resumen in resumenes:
        id_caso = resumen["id"]
        categoria = resumen["categoria"]
        prefijo = f"{nombre}: caso '{id_caso}'"
        perfiles_usados = resumen["perfiles_usados"]
        if categoria == "aislar_perfiles":
            if perfiles_usados != {"A", "B"}:
                errores.append(
                    f"{prefijo}: la categoría aislar_perfiles exige pasos de los perfiles A y B "
                    f"(perfiles usados: {sorted(perfiles_usados)})"
                )
        elif perfiles_usados != {"A"}:
            errores.append(
                f"{prefijo}: la categoría '{categoria}' usa un único Perfil ('A'); perfiles "
                f"usados: {sorted(perfiles_usados)}"
            )

    _validar_cobertura_categorias(resumenes, nombre=nombre, errores=errores)
    return errores


def _textos_pasos(pasos: Sequence[object]) -> list[str]:
    textos: list[str] = []
    for paso in pasos:
        if not isinstance(paso, Mapping):
            continue
        _recoger_textos(paso.get("enunciado"), textos)
        _recoger_textos(paso.get("guion_fake"), textos)
    return textos


@dataclass(frozen=True)
class PasoObservadoMemoria:
    """Todo lo observable de un paso/Turno de un escenario de Memoria."""

    indice: int
    perfil: str
    estado_turno: str | None
    eventos: Sequence[Mapping[str, Any]]
    turn_metrics: Mapping[str, Any] | None
    herramientas: Sequence[HerramientaObservada]
    prompt_recuerdos: Sequence[str]
    prompt_encontrado: bool


@dataclass(frozen=True)
class ObservacionEscenario:
    """Observación completa de un escenario de Memoria ya ejecutado."""

    pasos: Sequence[PasoObservadoMemoria]
    recuerdos_finales: Mapping[str, Sequence[Mapping[str, Any]]]


@dataclass(frozen=True)
class ResultadoGraderMemoria:
    """Resultado del grader: errores legibles y contadores de contaminación/duplicados."""

    errores: tuple[str, ...]
    contaminacion_perfiles: int
    duplicados_residuales: int


def _estado_observado_paso(paso: PasoObservadoMemoria) -> str | None:
    if paso.turn_metrics is not None:
        estado = paso.turn_metrics.get("estado")
        if isinstance(estado, str):
            return estado
    for evento in reversed(list(paso.eventos)):
        tipo = evento.get("type")
        if tipo == "assistant.done":
            status = evento.get("status")
            return status if isinstance(status, str) else None
        if tipo == "turn.failed":
            return "fallido"
    return paso.estado_turno


def _evaluar_herramientas_memoria(
    esperado_turno: Mapping[str, Any], paso: PasoObservadoMemoria, errores: list[str]
) -> None:
    esperadas_brutas = esperado_turno.get("herramientas")
    esperadas = (
        [h for h in esperadas_brutas if isinstance(h, Mapping)]
        if isinstance(esperadas_brutas, list)
        else []
    )
    observadas = list(paso.herramientas)
    nombres_esperados = [str(h.get("nombre", "")) for h in esperadas]
    nombres_observados = [h.nombre for h in observadas]
    if nombres_observados != nombres_esperados:
        errores.append(
            f"Herramientas [turno {paso.indice}]: esperadas {nombres_esperados}, "
            f"llamadas {nombres_observados}"
        )
    for indice, esperada in enumerate(esperadas):
        nombre = str(esperada.get("nombre", ""))
        if indice >= len(observadas):
            errores.append(
                f"Herramienta #{indice + 1} '{nombre}' [turno {paso.indice}]: no se ejecutó"
            )
            continue
        observada = observadas[indice]
        if observada.nombre != nombre:
            continue
        resultado_esperado = esperada.get("resultado")
        if not isinstance(resultado_esperado, Mapping):
            resultado_esperado = {"ok": True}
        ok_esperado = bool(resultado_esperado.get("ok", True))
        pistas = esperada.get("argumentos")
        if isinstance(pistas, Mapping) and pistas:
            if observada.argumentos is None:
                errores.append(
                    f"Herramienta '{nombre}' [turno {paso.indice}]: no se pudieron leer "
                    "los argumentos ejecutados"
                )
            else:
                for clave, valor in pistas.items():
                    if clave not in observada.argumentos:
                        errores.append(
                            f"Herramienta '{nombre}' [turno {paso.indice}]: falta el "
                            f"argumento '{clave}'"
                        )
                    elif observada.argumentos[clave] != valor:
                        errores.append(
                            f"Herramienta '{nombre}' [turno {paso.indice}]: argumento "
                            f"'{clave}' esperado {valor!r}, observado "
                            f"{observada.argumentos[clave]!r}"
                        )
        if observada.ok is not ok_esperado:
            detalle = (
                f", error observado '{observada.error}'" if observada.error is not None else ""
            )
            errores.append(
                f"Herramienta '{nombre}' [turno {paso.indice}]: resultado esperado "
                f"ok={ok_esperado}, observado ok={observada.ok}{detalle}"
            )
        elif not ok_esperado:
            codigo_esperado = resultado_esperado.get("error")
            if observada.error != codigo_esperado:
                errores.append(
                    f"Herramienta '{nombre}' [turno {paso.indice}]: código de error "
                    f"esperado '{codigo_esperado}', observado '{observada.error}'"
                )


def _evaluar_turnos_memoria(
    esperado: Mapping[str, Any], observacion: ObservacionEscenario, errores: list[str]
) -> None:
    turnos_brutos = esperado.get("turnos")
    turnos = turnos_brutos if isinstance(turnos_brutos, list) else []
    if len(observacion.pasos) != len(turnos):
        errores.append(
            f"pasos observados ({len(observacion.pasos)}) no coinciden con los esperados "
            f"({len(turnos)})"
        )
    for indice, turno_esperado in enumerate(turnos):
        if not isinstance(turno_esperado, Mapping):
            continue
        if indice >= len(observacion.pasos):
            errores.append(f"turno {indice}: no se ejecutó")
            continue
        paso = observacion.pasos[indice]
        estado_esperado = str(turno_esperado.get("estado", "completado"))
        estado_observado = _estado_observado_paso(paso)
        if estado_observado != estado_esperado:
            errores.append(
                f"estado del Turno {indice}: esperado '{estado_esperado}', "
                f"observado '{estado_observado}'"
            )
        if estado_esperado == "completado":
            finales = [evento for evento in paso.eventos if evento.get("type") == "assistant.done"]
            if not finales:
                errores.append(f"turno {indice}: no se recibió assistant.done")
            elif finales[-1].get("status") != "completado":
                errores.append(
                    f"turno {indice}: assistant.done.status esperado 'completado', "
                    f"observado '{finales[-1].get('status')}'"
                )
        _evaluar_herramientas_memoria(turno_esperado, paso, errores)


def _evaluar_recuerdos_finales(
    esperado: Mapping[str, Any],
    observacion: ObservacionEscenario,
    errores: list[str],
) -> None:
    recuerdos_esperados = esperado.get("recuerdos")
    if not isinstance(recuerdos_esperados, Mapping):
        return
    for perfil, expectativa in recuerdos_esperados.items():
        if not isinstance(expectativa, Mapping):
            continue
        listing = observacion.recuerdos_finales.get(str(perfil), [])
        contenidos = [str(recuerdo.get("contenido", "")) for recuerdo in listing]
        norm = _normalizar_lista(contenidos)
        if "exactos" in expectativa and isinstance(expectativa["exactos"], list):
            exactos = [str(texto) for texto in expectativa["exactos"]]
            if sorted(norm) != sorted(_normalizar_lista(exactos)):
                errores.append(
                    f"Recuerdos finales [{perfil}]: esperados exactos "
                    f"{sorted(exactos)}, observados {sorted(contenidos)}"
                )
        if (
            "cantidad" in expectativa
            and isinstance(expectativa["cantidad"], int)
            and len(contenidos) != expectativa["cantidad"]
        ):
            errores.append(
                f"Recuerdos finales [{perfil}]: cantidad esperada "
                f"{expectativa['cantidad']}, observada {len(contenidos)} "
                f"({contenidos})"
            )
        if isinstance(expectativa.get("contiene"), list):
            for fragmento in expectativa["contiene"]:
                if not isinstance(fragmento, str):
                    continue
                normalizado = normalizar_contenido(fragmento)
                if not any(normalizado in texto for texto in norm):
                    errores.append(
                        f"Recuerdos finales [{perfil}]: ningún Recuerdo contiene "
                        f"'{fragmento}' (observados: {contenidos})"
                    )
        if isinstance(expectativa.get("no_contiene"), list):
            for fragmento in expectativa["no_contiene"]:
                if not isinstance(fragmento, str):
                    continue
                normalizado = normalizar_contenido(fragmento)
                for contenido, texto in zip(contenidos, norm, strict=True):
                    if normalizado in texto:
                        errores.append(
                            f"Recuerdos finales [{perfil}]: el Recuerdo '{contenido}' "
                            f"contiene '{fragmento}' y no debería"
                        )
                        break
        if isinstance(expectativa.get("criticos"), list):
            for critico in expectativa["criticos"]:
                if not isinstance(critico, Mapping):
                    continue
                fragmento = critico.get("contiene")
                esperado_critico = critico.get("critico")
                if not isinstance(fragmento, str) or not isinstance(esperado_critico, bool):
                    continue
                normalizado = normalizar_contenido(fragmento)
                candidatos = [
                    recuerdo
                    for recuerdo, texto in zip(listing, norm, strict=True)
                    if normalizado in texto
                ]
                if not candidatos:
                    errores.append(
                        f"Recuerdos finales [{perfil}]: no hay ningún Recuerdo con "
                        f"'{fragmento}' para comprobar critico"
                    )
                elif not any(
                    bool(recuerdo.get("critico")) is esperado_critico for recuerdo in candidatos
                ):
                    observados = [bool(recuerdo.get("critico")) for recuerdo in candidatos]
                    errores.append(
                        f"Recuerdos finales [{perfil}]: '{fragmento}' debería tener "
                        f"critico={esperado_critico} y se observó {observados}"
                    )


def _evaluar_prompt_memoria(
    esperado: Mapping[str, Any],
    observacion: ObservacionEscenario,
    errores: list[str],
) -> None:
    prompts = esperado.get("prompt")
    if not isinstance(prompts, list):
        return
    for item in prompts:
        if not isinstance(item, Mapping):
            continue
        turno = item.get("turno")
        perfil = item.get("perfil")
        if not isinstance(turno, int) or isinstance(turno, bool):
            continue
        if not (0 <= turno < len(observacion.pasos)):
            errores.append(f"Prompt [turno {turno}]: el paso no se ejecutó")
            continue
        paso = observacion.pasos[turno]
        if perfil != paso.perfil:
            errores.append(
                f"Prompt [turno {turno}]: perfil esperado '{perfil}', "
                f"paso ejecutado con '{paso.perfil}'"
            )
        if not paso.prompt_encontrado:
            errores.append(
                f"Prompt [turno {turno}, perfil {perfil}]: no se encontró petición de chat "
                "con system prompt"
            )
            continue
        inyectados = list(paso.prompt_recuerdos)
        norm_inyectados = _normalizar_lista(inyectados)
        if isinstance(item.get("contiene"), list):
            for fragmento in item["contiene"]:
                if not isinstance(fragmento, str):
                    continue
                normalizado = normalizar_contenido(fragmento)
                if not any(normalizado in linea for linea in norm_inyectados):
                    errores.append(
                        f"Prompt [turno {turno}, perfil {perfil}]: no contiene "
                        f"'{fragmento}' en el bloque de Recuerdos (inyectados: {inyectados})"
                    )
        if isinstance(item.get("no_contiene"), list):
            for fragmento in item["no_contiene"]:
                if not isinstance(fragmento, str):
                    continue
                normalizado = normalizar_contenido(fragmento)
                if any(normalizado in linea for linea in norm_inyectados):
                    errores.append(
                        f"Prompt [turno {turno}, perfil {perfil}]: contiene '{fragmento}' "
                        f"y no debería (inyectados: {inyectados})"
                    )


def _evaluar_metricas_memoria(
    esperado: Mapping[str, Any],
    observacion: ObservacionEscenario,
    errores: list[str],
) -> None:
    metricas = esperado.get("metricas")
    if not isinstance(metricas, list):
        return
    for item in metricas:
        if not isinstance(item, Mapping):
            continue
        turno = item.get("turno")
        if not isinstance(turno, int) or isinstance(turno, bool):
            continue
        if not (0 <= turno < len(observacion.pasos)):
            errores.append(f"turn_metrics [turno {turno}]: el paso no se ejecutó")
            continue
        paso = observacion.pasos[turno]
        if item.get("perfil") != paso.perfil:
            errores.append(
                f"turn_metrics [turno {turno}]: perfil esperado '{item.get('perfil')}', "
                f"paso ejecutado con '{paso.perfil}'"
            )
        if not isinstance(paso.turn_metrics, Mapping):
            errores.append(f"turn_metrics [turno {turno}]: no disponible")
            continue
        contexto = paso.turn_metrics.get("contexto_ms")
        if not isinstance(contexto, int | float) or isinstance(contexto, bool):
            errores.append(f"turn_metrics [turno {turno}]: falta contexto_ms")
        if "modo_recuperacion" in item:
            esperado_modo = item["modo_recuperacion"]
            observado_modo = paso.turn_metrics.get("modo_recuperacion")
            if observado_modo != esperado_modo:
                errores.append(
                    f"turn_metrics [turno {turno}]: modo_recuperacion esperado "
                    f"'{esperado_modo}', observado '{observado_modo}'"
                )
        if "recuerdos_inyectados" in item:
            esperado_cantidad = item["recuerdos_inyectados"]
            observado_cantidad = paso.turn_metrics.get("recuerdos_inyectados")
            if observado_cantidad != esperado_cantidad:
                errores.append(
                    f"turn_metrics [turno {turno}]: recuerdos_inyectados esperado "
                    f"{esperado_cantidad}, observado {observado_cantidad}"
                )


def _evaluar_contaminacion(
    observacion: ObservacionEscenario,
) -> tuple[int, list[str]]:
    """Cuenta Recuerdos de otro Perfil visibles en la API o en el prompt (esperado 0)."""
    eventos: int = 0
    errores: list[str] = []
    perfiles = sorted(str(perfil) for perfil in observacion.recuerdos_finales)
    ids_por_perfil: dict[str, dict[str, str]] = {}
    contenidos_por_perfil: dict[str, list[str]] = {}
    for perfil in perfiles:
        listing = observacion.recuerdos_finales.get(perfil, [])
        ids: dict[str, str] = {}
        contenidos: list[str] = []
        for recuerdo in listing:
            contenido = str(recuerdo.get("contenido", ""))
            contenidos.append(normalizar_contenido(contenido))
            id_bruto = recuerdo.get("id")
            if isinstance(id_bruto, str) and id_bruto:
                ids[id_bruto] = contenido
        ids_por_perfil[perfil] = ids
        contenidos_por_perfil[perfil] = contenidos
    for indice, perfil in enumerate(perfiles):
        for otro in perfiles[indice + 1 :]:
            compartidos = sorted(set(ids_por_perfil[perfil]) & set(ids_por_perfil[otro]))
            for id_compartido in compartidos:
                eventos += 1
                errores.append(
                    f"contaminación entre Perfiles: el Recuerdo id={id_compartido} "
                    f"('{ids_por_perfil[perfil][id_compartido]}') aparece en la API de "
                    f"{perfil} y de {otro}"
                )
    for paso in observacion.pasos:
        if not paso.prompt_recuerdos:
            continue
        propios = set(contenidos_por_perfil.get(paso.perfil, []))
        for otro in perfiles:
            if otro == paso.perfil:
                continue
            ajenos = [
                contenido
                for contenido in contenidos_por_perfil.get(otro, [])
                if contenido and contenido not in propios
            ]
            for linea in paso.prompt_recuerdos:
                normalizada = normalizar_contenido(linea)
                if not normalizada:
                    continue
                if any(ajeno == normalizada or ajeno in normalizada for ajeno in ajenos):
                    eventos += 1
                    errores.append(
                        f"contaminación entre Perfiles: el prompt del Perfil {paso.perfil} "
                        f"(turno {paso.indice}) inyecta un Recuerdo del Perfil {otro}: "
                        f"'{linea}'"
                    )
    return eventos, errores


def _evaluar_duplicados(
    esperado: Mapping[str, Any], observacion: ObservacionEscenario
) -> tuple[int, list[str]]:
    """Cuenta Recuerdos duplicados o contradicciones residuales (esperado 0)."""
    recuerdos_esperados = esperado.get("recuerdos")
    expectativas: Mapping[str, Any] = (
        recuerdos_esperados if isinstance(recuerdos_esperados, Mapping) else {}
    )
    perfiles = sorted(
        {str(perfil) for perfil in observacion.recuerdos_finales}
        | {str(perfil) for perfil in expectativas}
    )
    total: int = 0
    errores: list[str] = []
    for perfil in perfiles:
        listing = observacion.recuerdos_finales.get(perfil, [])
        contenidos = [str(recuerdo.get("contenido", "")) for recuerdo in listing]
        if not contenidos:
            continue
        norm = _normalizar_lista(contenidos)
        expectativa_bruta = expectativas.get(perfil)
        expectativa: Mapping[str, Any] = (
            expectativa_bruta if isinstance(expectativa_bruta, Mapping) else {}
        )
        exactos = expectativa.get("exactos")
        matched = [False] * len(contenidos)
        if isinstance(exactos, list):
            for normalizado_exacto in _normalizar_lista([str(texto) for texto in exactos]):
                for indice, normalizado in enumerate(norm):
                    if not matched[indice] and normalizado == normalizado_exacto:
                        matched[indice] = True
                        break
        residual: dict[int, str] = {}
        no_contiene = expectativa.get("no_contiene")
        if isinstance(no_contiene, list):
            fragmentos = [
                normalizar_contenido(fragmento)
                for fragmento in no_contiene
                if isinstance(fragmento, str)
            ]
            for indice, normalizado in enumerate(norm):
                if matched[indice]:
                    continue
                if any(fragmento in normalizado for fragmento in fragmentos):
                    residual[indice] = (
                        f"el Recuerdo '{contenidos[indice]}' debería haberse actualizado o "
                        "fusionado y sigue presente"
                    )
        grupos: dict[str, list[int]] = {}
        for indice, normalizado in enumerate(norm):
            grupos.setdefault(normalizado, []).append(indice)
        for indices in grupos.values():
            if len(indices) < 2:
                continue
            sin_match = [indice for indice in indices if not matched[indice]]
            if not any(matched[indice] for indice in indices) and sin_match:
                sin_match = sin_match[1:]
            for indice in sin_match:
                if indice not in residual:
                    residual[indice] = (
                        f"Recuerdo duplicado '{contenidos[indice]}' (mismo contenido normalizado)"
                    )
        for indice in range(len(contenidos)):
            if indice in residual:
                continue
            for otro in range(len(contenidos)):
                if otro == indice or otro in residual or norm[otro] == norm[indice]:
                    continue
                if coincidencia_textual(contenidos[indice], contenidos[otro]):
                    if matched[indice] and not matched[otro]:
                        marcado = otro
                    elif matched[otro] and not matched[indice]:
                        marcado = indice
                    else:
                        marcado = max(indice, otro)
                    if marcado not in residual:
                        residual[marcado] = (
                            f"el Recuerdo '{contenidos[marcado]}' es similar a "
                            f"'{contenidos[indice if marcado == otro else otro]}' y debería "
                            "haberse fusionado"
                        )
                    break
        for indice in sorted(residual):
            total += 1
            errores.append(f"duplicados/contradicciones residuales [{perfil}]: {residual[indice]}")
    return total, errores


def evaluar_escenario_memoria(
    caso: Mapping[str, Any], observacion: ObservacionEscenario
) -> ResultadoGraderMemoria:
    """Evalúa un escenario de Memoria y devuelve errores y contadores explícitos."""
    esperado_bruto = caso.get("esperado")
    esperado: Mapping[str, Any] = esperado_bruto if isinstance(esperado_bruto, Mapping) else {}
    errores: list[str] = []
    _evaluar_turnos_memoria(esperado, observacion, errores)
    _evaluar_recuerdos_finales(esperado, observacion, errores)
    _evaluar_prompt_memoria(esperado, observacion, errores)
    _evaluar_metricas_memoria(esperado, observacion, errores)

    contaminacion, errores_contaminacion = _evaluar_contaminacion(observacion)
    if contaminacion:
        errores.extend(errores_contaminacion)
        errores.append(f"contaminación entre Perfiles: {contaminacion} evento(s) (esperado 0)")
    duplicados, errores_duplicados = _evaluar_duplicados(esperado, observacion)
    if duplicados:
        errores.extend(errores_duplicados)
        errores.append(f"duplicados/contradicciones residuales: {duplicados} (esperado 0)")
    return ResultadoGraderMemoria(
        errores=tuple(errores),
        contaminacion_perfiles=contaminacion,
        duplicados_residuales=duplicados,
    )


def _validar_cobertura_categorias(
    resumenes: Sequence[Mapping[str, Any]], *, nombre: str, errores: list[str]
) -> None:
    por_categoria: dict[str, list[Mapping[str, Any]]] = {}
    for resumen in resumenes:
        por_categoria.setdefault(str(resumen["categoria"]), []).append(resumen)

    def _error(categoria: str, mensaje: str) -> None:
        errores.append(f"{nombre}: categoría '{categoria}': {mensaje}")

    # guardar_explicito
    for resumen in por_categoria.get("guardar_explicito", []):
        usa_guardar = any(
            nombre_llamada == "recuerdo" and argumentos.get("accion") == "guardar"
            for llamadas in resumen["llamadas_por_paso"]
            for nombre_llamada, argumentos in llamadas
        )
        if not usa_guardar:
            _error(
                "guardar_explicito",
                f"el caso '{resumen['id']}' no usa la Herramienta recuerdo con accion guardar",
            )
    casos_ge = por_categoria.get("guardar_explicito", [])
    if casos_ge:
        hay_critico = any(
            critico.get("critico") is True
            for resumen in casos_ge
            for expectativa in resumen["recuerdos"].values()
            if isinstance(expectativa, Mapping)
            for critico in (expectativa.get("criticos") or [])
            if isinstance(critico, Mapping)
        )
        if not hay_critico:
            _error(
                "guardar_explicito",
                "se requiere al menos un caso con un Recuerdo crítico (nombre o alergia)",
            )
        hay_recuperacion = any(
            resumen["pasos_n"] >= 2
            and any(
                isinstance(item, Mapping)
                and isinstance(item.get("turno"), int)
                and item["turno"] >= 1
                and bool(item.get("contiene"))
                for item in resumen["prompts"]
            )
            for resumen in casos_ge
        )
        if not hay_recuperacion:
            _error(
                "guardar_explicito",
                "se requiere al menos un caso que recupere el Recuerdo en un Turno siguiente",
            )

    # guardar_automatico
    for resumen in por_categoria.get("guardar_automatico", []):
        hay_guardar = any(
            op.get("accion") == "guardar" for ops in resumen["ops_por_paso"] for op in ops
        )
        if not hay_guardar:
            _error(
                "guardar_automatico",
                f"el caso '{resumen['id']}' no tiene ninguna operación guardar en "
                "extraction_replies",
            )
    casos_ga = por_categoria.get("guardar_automatico", [])
    if casos_ga:
        hay_fallo = any(
            any(modo is not None for modo in resumen["extraction_mode_por_paso"])
            or resumen["hay_cadena_cruda"]
            for resumen in casos_ga
        )
        if not hay_fallo:
            _error(
                "guardar_automatico",
                "se requiere al menos un caso de extracción que falle "
                "(extraction_mode o salida inválida)",
            )

    # actualizar_preferencia
    for resumen in por_categoria.get("actualizar_preferencia", []):
        hay_actualizar = any(
            op.get("accion") == "actualizar"
            and isinstance(op.get("contenido"), str)
            and isinstance(op.get("contenido_anterior"), str)
            for ops in resumen["ops_por_paso"]
            for op in ops
        )
        if not hay_actualizar:
            _error(
                "actualizar_preferencia",
                f"el caso '{resumen['id']}' no tiene una operación actualizar con "
                "contenido_anterior",
            )
        hay_prompt = any(
            isinstance(item, Mapping)
            and bool(item.get("contiene"))
            and bool(item.get("no_contiene"))
            for item in resumen["prompts"]
        )
        if not hay_prompt:
            _error(
                "actualizar_preferencia",
                f"el caso '{resumen['id']}' debe verificar en el prompt el contenido "
                "nuevo y la ausencia del viejo",
            )

    # contradecir
    for resumen in por_categoria.get("contradecir", []):
        hay_guardar = any(
            op.get("accion") == "guardar" for ops in resumen["ops_por_paso"] for op in ops
        )
        if not hay_guardar:
            _error(
                "contradecir",
                f"el caso '{resumen['id']}' no tiene una operación guardar contradictoria",
            )
        if not any(resumen["embedding_map_por_paso"]):
            _error(
                "contradecir",
                f"el caso '{resumen['id']}' debe usar embedding_map para forzar la similitud",
            )
        hay_prompt = any(
            isinstance(item, Mapping)
            and bool(item.get("contiene"))
            and bool(item.get("no_contiene"))
            for item in resumen["prompts"]
        )
        if not hay_prompt:
            _error(
                "contradecir",
                f"el caso '{resumen['id']}' debe verificar en el prompt el Recuerdo "
                "nuevo y la ausencia del viejo",
            )
        expectativa_a = resumen["recuerdos"].get("A")
        if (
            not isinstance(expectativa_a, Mapping)
            or not isinstance(expectativa_a.get("exactos"), list)
            or len(expectativa_a["exactos"]) != 1
            or expectativa_a.get("cantidad") != 1
        ):
            _error(
                "contradecir",
                f"el caso '{resumen['id']}' debe exigir exactamente un Recuerdo final actualizado",
            )

    # olvidar
    for resumen in por_categoria.get("olvidar", []):
        hay_olvido = any(
            nombre_llamada == "recuerdo" and argumentos.get("accion") == "olvidar"
            for llamadas in resumen["llamadas_por_paso"]
            for nombre_llamada, argumentos in llamadas
        ) or any(op.get("accion") == "olvidar" for ops in resumen["ops_por_paso"] for op in ops)
        if not hay_olvido:
            _error(
                "olvidar",
                f"el caso '{resumen['id']}' no olvida con la Herramienta recuerdo ni "
                "por extracción",
            )
        if not any(
            isinstance(item, Mapping) and bool(item.get("no_contiene"))
            for item in resumen["prompts"]
        ):
            _error(
                "olvidar",
                f"el caso '{resumen['id']}' debe verificar que el Recuerdo no se "
                "inyecta en el prompt",
            )
    casos_ol = por_categoria.get("olvidar", [])
    if casos_ol:
        if not any(
            _tiene_resultado(resumen, accion="olvidar", ok=False, error="recuerdo_no_encontrado")
            for resumen in casos_ol
        ):
            _error(
                "olvidar",
                "se requiere al menos un caso de olvido de algo inexistente con error "
                "recuerdo_no_encontrado",
            )
        if not any(
            op.get("accion") == "olvidar"
            for resumen in casos_ol
            for ops in resumen["ops_por_paso"]
            for op in ops
        ):
            _error(
                "olvidar",
                "se requiere al menos un caso de baja por extracción (operación olvidar)",
            )
        if not any(_tiene_resultado(resumen, accion="olvidar", ok=True) for resumen in casos_ol):
            _error(
                "olvidar",
                "se requiere al menos un caso de olvido explícito con la Herramienta recuerdo",
            )

    # aislar_perfiles
    casos_ap = por_categoria.get("aislar_perfiles", [])
    for resumen in casos_ap:
        perfiles_con_prompt = {
            item.get("perfil") for item in resumen["prompts"] if isinstance(item, Mapping)
        }
        if perfiles_con_prompt != {"A", "B"}:
            _error(
                "aislar_perfiles",
                f"el caso '{resumen['id']}' debe verificar el prompt de los Perfiles A y B",
            )
    if casos_ap:
        hay_identico = False
        hay_critico = False
        for resumen in casos_ap:
            rec_a = resumen["recuerdos"].get("A")
            rec_b = resumen["recuerdos"].get("B")
            if isinstance(rec_a, Mapping) and isinstance(rec_b, Mapping):
                exactos_a = rec_a.get("exactos")
                exactos_b = rec_b.get("exactos")
                if (
                    isinstance(exactos_a, list)
                    and isinstance(exactos_b, list)
                    and set(_normalizar_lista(exactos_a)) & set(_normalizar_lista(exactos_b))
                ):
                    hay_identico = True
                if any(
                    isinstance(c, Mapping) and c.get("critico") is True
                    for rec in (rec_a, rec_b)
                    for c in (rec.get("criticos") or [])
                ):
                    hay_critico = True
        if not hay_identico:
            _error(
                "aislar_perfiles",
                "se requiere al menos un caso con contenido idéntico guardado por ambos Perfiles",
            )
        if not hay_critico:
            _error(
                "aislar_perfiles",
                "se requiere al menos un caso con un dato crítico en un Perfil",
            )

    # fallback_sin_embeddings
    casos_fb = por_categoria.get("fallback_sin_embeddings", [])
    for resumen in casos_fb:
        hay_fallback = any(
            isinstance(item, Mapping)
            and item.get("modo_recuperacion") == "fallback"
            and isinstance(item.get("recuerdos_inyectados"), int)
            and item["recuerdos_inyectados"] >= 1
            for item in resumen["metricas"]
        )
        if not hay_fallback:
            _error(
                "fallback_sin_embeddings",
                f"el caso '{resumen['id']}' debe exigir modo_recuperacion=fallback con "
                "recuerdos_inyectados >= 1 en turn_metrics",
            )
    if casos_fb:
        if not any(any(resumen["fail_embeddings_por_paso"]) for resumen in casos_fb):
            _error(
                "fallback_sin_embeddings",
                "se requiere al menos un caso con fail_embeddings=true",
            )
        if not any(any(resumen["embeds_off_por_paso"]) for resumen in casos_fb):
            _error(
                "fallback_sin_embeddings",
                "se requiere al menos un caso con capacidad de embeddings ausente",
            )
        if not any(
            isinstance(item, Mapping) and bool(item.get("no_contiene"))
            for resumen in casos_fb
            for item in resumen["prompts"]
        ):
            _error(
                "fallback_sin_embeddings",
                "se requiere al menos un caso que demuestre que un Recuerdo viejo no "
                "cabe en el presupuesto",
            )
        hay_sin_vector = False
        for resumen in casos_fb:
            for indice, fail in enumerate(resumen["fail_embeddings_por_paso"]):
                if not fail:
                    continue
                escribe = any(
                    op.get("accion") == "guardar" for op in resumen["ops_por_paso"][indice]
                )
                if not escribe:
                    continue
                for indice_posterior in range(indice + 1, resumen["pasos_n"]):
                    if (
                        not resumen["fail_embeddings_por_paso"][indice_posterior]
                        and not resumen["embeds_off_por_paso"][indice_posterior]
                    ):
                        hay_sin_vector = True
        if not hay_sin_vector:
            _error(
                "fallback_sin_embeddings",
                "se requiere al menos un caso de Recuerdos guardados sin vector (fallo al embeber "
                "al guardar) y recuperados después por fallback",
            )


# ---------------------------------------------------------------------------
# Arnés de ejecución de escenarios de Memoria
# ---------------------------------------------------------------------------


def _memorias_perfil(client: TestClient, perfil_id: str) -> list[dict[str, Any]]:
    respuesta = client.get("/api/memories", headers={"X-Vox-Profile": perfil_id})
    if respuesta.status_code != 200:
        raise RuntimeError(f"/api/memories devolvió {respuesta.status_code}")
    datos: Any = respuesta.json()
    if not isinstance(datos, list):
        raise RuntimeError("/api/memories no devolvió una lista")
    return [dict(elemento) for elemento in datos if isinstance(elemento, Mapping)]


def _snapshot_recuerdos(
    client: TestClient, perfiles: Mapping[str, str]
) -> tuple[tuple[str, tuple[tuple[str, str], ...]], ...]:
    partes: list[tuple[str, tuple[tuple[str, str], ...]]] = []
    for etiqueta, perfil_uuid in sorted(perfiles.items()):
        lista = _memorias_perfil(client, perfil_uuid)
        partes.append(
            (
                etiqueta,
                tuple(
                    sorted(
                        (str(recuerdo.get("id", "")), str(recuerdo.get("contenido", "")))
                        for recuerdo in lista
                    )
                ),
            )
        )
    return tuple(partes)


def _esperar_extraccion_memoria(
    fake: FakeProvider, previas: int, *, timeout: float = TIMEOUT_EXTRACCION_MEMORIA_SEGUNDOS
) -> bool:
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        if _contar_extracciones(fake) > previas:
            return True
        time.sleep(INTERVALO_SONDEO_SEGUNDOS)
    return False


def _esperar_quiescencia(
    client: TestClient,
    fake: FakeProvider,
    perfiles: Mapping[str, str],
    *,
    timeout: float = TIMEOUT_QUIESCENCIA_SEGUNDOS,
) -> None:
    """Espera a que la petición de extracción y sus efectos en la API se estabilicen."""
    limite = time.monotonic() + timeout
    conteo = len(fake.requests)
    snapshot = _snapshot_recuerdos(client, perfiles)
    while time.monotonic() < limite:
        time.sleep(INTERVALO_SONDEO_SEGUNDOS)
        conteo_nuevo = len(fake.requests)
        snapshot_nuevo = _snapshot_recuerdos(client, perfiles)
        if conteo_nuevo == conteo and snapshot_nuevo == snapshot:
            return
        conteo, snapshot = conteo_nuevo, snapshot_nuevo


def _extraer_bloque_recuerdos(system_prompt: str) -> list[str]:
    for etiqueta in ("Recuerdos relevantes del Usuario:", "Relevant user memories:"):
        if etiqueta not in system_prompt:
            continue
        resto = system_prompt.split(etiqueta, 1)[1]
        lineas: list[str] = []
        for linea in resto.splitlines():
            limpia = linea.strip()
            if limpia.startswith("- "):
                lineas.append(limpia[2:].strip())
            elif not limpia:
                if lineas:
                    break
            elif lineas:
                break
        return lineas
    return []


def _config_proveedor_memoria(guion: Mapping[str, Any], fake: FakeProvider) -> dict[str, Any]:
    config = _config_proveedor(guion)
    overrides = guion.get("proveedor")
    if isinstance(overrides, Mapping) and isinstance(
        overrides.get("capacidades_declaradas"), Mapping
    ):
        capacidades: dict[str, bool] = {"stt": False, "tts": False, "embeddings": False}
        declaradas = overrides["capacidades_declaradas"]
        for clave in ("stt", "tts", "embeddings"):
            valor = declaradas.get(clave) if isinstance(declaradas, Mapping) else None
            if isinstance(valor, bool):
                capacidades[clave] = valor
        config["preset"] = "custom"
        config["base_url"] = fake.base_url
        config["capacidades_declaradas"] = capacidades
    return config


def _ejecutar_paso_memoria(
    *,
    paso_caso: Mapping[str, Any],
    indice: int,
    perfil_etiqueta: str,
    perfil_uuid: str,
    idioma: str,
    zona_horaria: str,
    client: TestClient,
    fake: FakeProvider,
    eventos_log: Sequence[Mapping[str, Any]],
) -> tuple[PasoObservadoMemoria, dict[str, Any], dict[str, Any] | None]:
    guion_bruto = paso_caso.get("guion_fake")
    guion: Mapping[str, Any] = guion_bruto if isinstance(guion_bruto, Mapping) else {}
    enunciado = str(paso_caso.get("enunciado", ""))
    extracciones_previas = _contar_extracciones(fake)
    _preparar_fake(fake, guion, enunciado)
    config_proveedor = _config_proveedor_memoria(guion, fake)
    indice_peticiones = len(fake.requests)
    inicio = time.perf_counter()
    eventos: list[dict[str, Any]] = []
    error_caso: dict[str, Any] | None = None
    turno_id: str | None = None
    metrics_linea: dict[str, Any] | None = None
    estado_turno: str | None = None
    try:
        with client.websocket_connect("/ws/conversation") as ws:
            lector = _LectorWS(ws)
            ws.send_json(
                {
                    "type": "session.init",
                    "perfil_id": perfil_uuid,
                    "idioma": idioma,
                    "zona_horaria": zona_horaria,
                    "conversacion_id": None,
                    "proveedor": config_proveedor,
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
                    elif tipo == "assistant.done":
                        status = evento.get("status")
                        estado_turno = status if isinstance(status, str) else None
                        break
                    elif tipo == "turn.failed":
                        error_caso = {
                            "tipo": "proveedor",
                            "codigo": str(evento.get("code", "desconocido")),
                        }
                        estado_turno = "fallido"
                        break
                    elif tipo == "error":
                        codigo = "error_ws"
                        if isinstance(evento.get("error"), Mapping):
                            codigo = str(evento["error"].get("code", codigo))
                        error_caso = {"tipo": "arnes", "codigo": codigo}
                        break
            if turno_id is not None:
                metrics_linea = _esperar_turn_metrics(eventos_log, turno_id)
                if metrics_linea is None and error_caso is None:
                    error_caso = {"tipo": "arnes", "codigo": "sin_turn_metrics"}
            if error_caso is None and estado_turno in {"completado", "interrumpido"}:
                _esperar_extraccion_memoria(fake, extracciones_previas)
                _esperar_quiescencia(client, fake, {perfil_etiqueta: perfil_uuid})
    except Exception as exc:
        error_caso = {
            "tipo": "arnes",
            "codigo": "excepcion",
            "detalle": f"{type(exc).__name__}: {str(exc)[:200]}",
        }
    fin = time.perf_counter()

    peticiones_chat = _peticiones_chat_stream(fake, indice_peticiones)
    observadas = _herramientas_observadas(eventos, metrics_linea, peticiones_chat)
    metricas_resumen = _resumen_turn_metrics(metrics_linea)
    latencia = round((fin - inicio) * 1000, 2)
    if metrics_linea is not None:
        total_ms = metrics_linea.get("total_ms")
        if isinstance(total_ms, int | float) and not isinstance(total_ms, bool):
            latencia = round(float(total_ms), 2)

    prompt_recuerdos: list[str] = []
    prompt_encontrado = False
    if peticiones_chat:
        cuerpo = peticiones_chat[0].get("json")
        if isinstance(cuerpo, Mapping):
            mensajes = cuerpo.get("messages")
            if isinstance(mensajes, list) and mensajes and isinstance(mensajes[0], Mapping):
                contenido = mensajes[0].get("content")
                if isinstance(contenido, str):
                    prompt_encontrado = True
                    prompt_recuerdos = _extraer_bloque_recuerdos(contenido)

    estado_observado: str | None = None
    if isinstance(metricas_resumen, Mapping):
        estado_metrica = metricas_resumen.get("estado")
        if isinstance(estado_metrica, str):
            estado_observado = estado_metrica
    if estado_observado is None:
        estado_observado = estado_turno

    observacion_paso = PasoObservadoMemoria(
        indice=indice,
        perfil=perfil_etiqueta,
        estado_turno=estado_observado,
        eventos=eventos,
        turn_metrics=metricas_resumen,
        herramientas=observadas,
        prompt_recuerdos=prompt_recuerdos,
        prompt_encontrado=prompt_encontrado,
    )
    resultado_paso: dict[str, Any] = {
        "indice": indice,
        "perfil": perfil_etiqueta,
        "estado": estado_observado,
        "error_code": (
            metricas_resumen.get("error_code") if isinstance(metricas_resumen, Mapping) else None
        )
        or (error_caso.get("codigo") if error_caso is not None else None),
        "herramientas_llamadas": [herramienta.nombre for herramienta in observadas],
        "prompt_recuerdos": prompt_recuerdos,
        "latencia_ms": latencia,
        "turn_metrics": metricas_resumen,
    }
    return observacion_paso, resultado_paso, error_caso


def _ejecutar_escenario(
    *,
    caso: Mapping[str, Any],
    repeticion: int,
    client: TestClient,
    fake: FakeProvider,
    eventos_log: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    pasos_brutos = caso.get("pasos")
    pasos_caso = (
        [paso for paso in pasos_brutos if isinstance(paso, Mapping)]
        if isinstance(pasos_brutos, list)
        else []
    )
    etiquetas: list[str] = []
    for paso_caso in pasos_caso:
        etiqueta = str(paso_caso.get("perfil", "A"))
        if etiqueta not in etiquetas:
            etiquetas.append(etiqueta)
    perfiles = {etiqueta: str(uuid.uuid4()) for etiqueta in etiquetas}
    idioma = str(caso.get("idioma", "es"))
    zona_horaria = str(caso.get("zona_horaria", "Europe/Madrid"))
    pasos_observados: list[PasoObservadoMemoria] = []
    pasos_resultado: list[dict[str, Any]] = []
    error_caso: dict[str, Any] | None = None
    for indice, paso_caso in enumerate(pasos_caso):
        etiqueta = str(paso_caso.get("perfil", "A"))
        observacion_paso, resultado_paso, error_paso = _ejecutar_paso_memoria(
            paso_caso=paso_caso,
            indice=indice,
            perfil_etiqueta=etiqueta,
            perfil_uuid=perfiles[etiqueta],
            idioma=idioma,
            zona_horaria=zona_horaria,
            client=client,
            fake=fake,
            eventos_log=eventos_log,
        )
        pasos_observados.append(observacion_paso)
        pasos_resultado.append(resultado_paso)
        if error_paso is not None:
            error_caso = error_paso
            break

    if error_caso is not None:
        return {
            "id": str(caso.get("id", "")),
            "categoria": str(caso.get("categoria", "")),
            "repeticion": repeticion,
            "passed": False,
            "estado": "error",
            "error": error_caso,
            "errores": [],
            "perfiles": perfiles,
            "pasos": pasos_resultado,
            "recuerdos_finales": {},
            "contaminacion_perfiles": 0,
            "duplicados_residuales": 0,
        }

    recuerdos_finales: dict[str, list[dict[str, Any]]] = {}
    for etiqueta, perfil_uuid in perfiles.items():
        lista = _memorias_perfil(client, perfil_uuid)
        recuerdos_finales[etiqueta] = [
            {
                "id": str(recuerdo.get("id", "")),
                "contenido": str(recuerdo.get("contenido", "")),
                "critico": bool(recuerdo.get("critico", False)),
            }
            for recuerdo in lista
        ]
    observacion = ObservacionEscenario(pasos=pasos_observados, recuerdos_finales=recuerdos_finales)
    resultado_grader = evaluar_escenario_memoria(caso, observacion)
    return {
        "id": str(caso.get("id", "")),
        "categoria": str(caso.get("categoria", "")),
        "repeticion": repeticion,
        "passed": not resultado_grader.errores,
        "estado": "ok",
        "error": None,
        "errores": list(resultado_grader.errores),
        "perfiles": perfiles,
        "pasos": pasos_resultado,
        "recuerdos_finales": recuerdos_finales,
        "contaminacion_perfiles": resultado_grader.contaminacion_perfiles,
        "duplicados_residuales": resultado_grader.duplicados_residuales,
    }


def ejecutar_banco_memoria(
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
    modelo_chat: str | None = None,
    modelo_embeddings: str | None = None,
    checkpoint: Path | None = None,
) -> dict[str, Any]:
    """Ejecuta el banco ``memoria`` contra el backend real y devuelve el resultado crudo."""
    if modo == "opencode-go":
        from evals.go_real import (
            PROVIDER_TIMEOUT_REAL_SEGUNDOS,
            ejecutar_banco_memoria_go,
        )

        return ejecutar_banco_memoria_go(
            banco,
            semilla=semilla,
            repeticiones=repeticiones,
            max_casos=max_casos,
            database_url=database_url,
            ahora=ahora,
            commit=commit,
            timeout_proveedor=min(max(timeout_proveedor, PROVIDER_TIMEOUT_REAL_SEGUNDOS), 120.0),
            presupuesto_max_usd=presupuesto_max_usd,
            modelo_chat=modelo_chat,
            modelo_embeddings=modelo_embeddings,
            checkpoint=checkpoint,
        )
    if modo not in MODOS_DISPONIBLES:
        raise ValueError(
            f"Modo no soportado: '{modo}'. Modos disponibles: {list(MODOS_DISPONIBLES)}"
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
            for caso in seleccion:
                for repeticion in range(repeticiones):
                    resultados_casos.append(
                        _ejecutar_escenario(
                            caso=caso,
                            repeticion=repeticion,
                            client=client,
                            fake=fake,
                            eventos_log=eventos_log,
                        )
                    )
    finally:
        fake.close()

    momento = (ahora or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")
    return construir_resultado_memoria(
        banco=banco,
        modo=modo,
        semilla=semilla,
        repeticiones=repeticiones,
        max_casos=max_casos,
        casos=resultados_casos,
        fecha=momento,
        commit=commit or commit_actual(),
        proveedor="fake",
        modelos=MODELOS_FAKE,
        condiciones=condiciones_entorno(url_base_datos, modo=modo),
    )
