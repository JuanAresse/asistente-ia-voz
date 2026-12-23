"""Grader determinista de tool calling para las evals de voz.

Verifica contra la expectativa del caso: estado del Turno, conjunto y orden de
Herramientas, pistas de argumentos y validez contra el esquema Pydantic de cada
Herramienta, resultado ok o código de error esperado, pasos, texto final y efectos
observables (eventos WebSocket o respuestas de la API REST del Perfil).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from app.tools.abrir_web import ArgsAbrirWeb
from app.tools.avisos import ArgsRecordatorio, ArgsTemporizador
from app.tools.buscar_web import ArgsBuscarWeb
from app.tools.clima import ArgsClima
from app.tools.hora_fecha import ArgsHoraFecha
from app.tools.listas import ArgsListas
from app.tools.notas import ArgsNotas
from app.tools.recuerdo import ArgsRecuerdo

MODELOS_ARGUMENTOS: dict[str, type[BaseModel]] = {
    "hora_fecha": ArgsHoraFecha,
    "clima": ArgsClima,
    "abrir_web": ArgsAbrirWeb,
    "recuerdo": ArgsRecuerdo,
    "notas": ArgsNotas,
    "listas": ArgsListas,
    "temporizador": ArgsTemporizador,
    "recordatorio": ArgsRecordatorio,
    "buscar_web": ArgsBuscarWeb,
}

ConsultarApi = Callable[[str, str], tuple[int, str]]


@dataclass(frozen=True)
class HerramientaObservada:
    """Una Herramienta ejecutada durante el Turno, tal como la observó el arnés."""

    nombre: str
    call_id: str
    ok: bool | None
    error: str | None = None
    argumentos: dict[str, Any] | None = None
    resultado: dict[str, Any] | None = None


@dataclass(frozen=True)
class ObservacionTurno:
    """Todo lo observable de un Turno ejecutado por el arnés."""

    eventos: Sequence[Mapping[str, Any]]
    estado: str
    error: Mapping[str, Any] | None
    turn_metrics: Mapping[str, Any] | None
    texto_final: str | None
    herramientas: Sequence[HerramientaObservada]
    consultar_api: ConsultarApi | None = None
    herramientas_ofrecidas: Sequence[str] | None = None
    logs: Sequence[Mapping[str, Any]] = ()


def _fragmentos(valor: object) -> list[str]:
    if isinstance(valor, str):
        return [valor]
    if isinstance(valor, list):
        return [elemento for elemento in valor if isinstance(elemento, str)]
    return []


def _estado_observado(observacion: ObservacionTurno) -> str | None:
    if observacion.turn_metrics is not None:
        estado = observacion.turn_metrics.get("estado")
        if isinstance(estado, str):
            return estado
    for evento in reversed(list(observacion.eventos)):
        tipo = evento.get("type")
        if tipo == "assistant.done":
            status = evento.get("status")
            return status if isinstance(status, str) else None
        if tipo == "turn.failed":
            return "fallido"
    return None


def _evaluar_herramientas(
    esperado: Mapping[str, Any], observacion: ObservacionTurno, errores: list[str]
) -> None:
    esperadas = esperado.get("herramientas")
    herramientas_esperadas: list[Mapping[str, Any]] = (
        [h for h in esperadas if isinstance(h, Mapping)] if isinstance(esperadas, list) else []
    )
    observadas = list(observacion.herramientas)
    nombres_esperados = [str(h.get("nombre", "")) for h in herramientas_esperadas]
    nombres_observados = [h.nombre for h in observadas]

    if esperado.get("sin_herramientas") is True:
        if observadas:
            errores.append(f"se esperaban 0 Herramientas y se llamaron {nombres_observados}")
        else:
            eventos_herramienta = [
                evento
                for evento in observacion.eventos
                if evento.get("type") in {"tool.activity", "browser.action", "web.sources"}
            ]
            if eventos_herramienta:
                errores.append("se esperaban 0 Herramientas y hubo eventos de Herramientas")
    elif nombres_observados != nombres_esperados:
        errores.append(
            f"Herramientas: esperadas {nombres_esperados}, llamadas {nombres_observados}"
        )

    for indice, herramienta_esperada in enumerate(herramientas_esperadas):
        nombre = str(herramienta_esperada.get("nombre", ""))
        if indice >= len(observadas):
            errores.append(f"Herramienta #{indice + 1} '{nombre}': no se ejecutó")
            continue
        observada = observadas[indice]
        if observada.nombre != nombre:
            continue

        resultado_esperado = herramienta_esperada.get("resultado")
        if not isinstance(resultado_esperado, Mapping):
            resultado_esperado = {"ok": True}
        ok_esperado = bool(resultado_esperado.get("ok", True))

        pistas = herramienta_esperada.get("argumentos")
        codigo_esperado = resultado_esperado.get("error")
        validar_esquema = ok_esperado or codigo_esperado != "argumentos_invalidos"
        if observada.argumentos is None:
            if validar_esquema:
                errores.append(
                    f"Herramienta '{nombre}': no se pudieron leer los argumentos ejecutados"
                )
        else:
            if isinstance(pistas, Mapping):
                for clave, valor in pistas.items():
                    if clave not in observada.argumentos:
                        errores.append(f"Herramienta '{nombre}': falta el argumento '{clave}'")
                    elif observada.argumentos[clave] != valor:
                        errores.append(
                            f"Herramienta '{nombre}': argumento '{clave}' esperado "
                            f"{valor!r}, observado {observada.argumentos[clave]!r}"
                        )
            if validar_esquema:
                modelo = MODELOS_ARGUMENTOS.get(nombre)
                if modelo is None:
                    errores.append(f"Herramienta '{nombre}': sin modelo de argumentos en el grader")
                else:
                    try:
                        modelo.model_validate(observada.argumentos)
                    except ValidationError as exc:
                        errores.append(
                            f"Herramienta '{nombre}': argumentos inválidos contra el esquema "
                            f"({exc.error_count()} errores)"
                        )

        if observada.ok is not ok_esperado:
            detalle = (
                f", error observado '{observada.error}'" if observada.error is not None else ""
            )
            errores.append(
                f"Herramienta '{nombre}': resultado esperado ok={ok_esperado}, "
                f"observado ok={observada.ok}{detalle}"
            )
        elif not ok_esperado:
            codigo_esperado = resultado_esperado.get("error")
            if observada.error != codigo_esperado:
                errores.append(
                    f"Herramienta '{nombre}': código de error esperado "
                    f"'{codigo_esperado}', observado '{observada.error}'"
                )


def _evaluar_pasos(
    esperado: Mapping[str, Any], observacion: ObservacionTurno, errores: list[str]
) -> None:
    turn_metrics = observacion.turn_metrics
    pasos = turn_metrics.get("pasos_herramientas") if isinstance(turn_metrics, Mapping) else None
    if not isinstance(pasos, int) or isinstance(pasos, bool):
        errores.append("no se pudo leer el número de pasos en turn_metrics")
        return
    maximo = esperado.get("pasos_max")
    if isinstance(maximo, int) and pasos > maximo:
        errores.append(f"pasos: esperado como máximo {maximo}, observado {pasos}")
    minimo = esperado.get("pasos_min")
    if isinstance(minimo, int) and pasos < minimo:
        errores.append(f"pasos: esperado al menos {minimo}, observado {pasos}")


def _evaluar_texto(
    esperado: Mapping[str, Any], observacion: ObservacionTurno, errores: list[str]
) -> None:
    texto = observacion.texto_final or ""
    if esperado.get("texto_no_vacio") is True and not texto.strip():
        errores.append("texto final: se esperaba texto no vacío")
    if "texto_contiene" in esperado:
        for fragmento in _fragmentos(esperado["texto_contiene"]):
            if fragmento not in texto:
                errores.append(f"texto final: no contiene '{fragmento}'")


def _evaluar_efectos(
    esperado: Mapping[str, Any], observacion: ObservacionTurno, errores: list[str]
) -> None:
    efectos = esperado.get("efectos")
    if not isinstance(efectos, list):
        return
    for efecto in efectos:
        if not isinstance(efecto, Mapping):
            continue
        tipo = efecto.get("tipo")
        if tipo == "evento":
            tipo_evento = str(efecto.get("evento", ""))
            iguales_brutos = efecto.get("iguales")
            iguales = iguales_brutos if isinstance(iguales_brutos, Mapping) else {}
            contiene = _fragmentos(efecto.get("contiene"))
            encontrado = any(
                evento.get("type") == tipo_evento
                and all(evento.get(clave) == valor for clave, valor in iguales.items())
                and all(
                    fragmento in json.dumps(dict(evento), ensure_ascii=False, default=str)
                    for fragmento in contiene
                )
                for evento in observacion.eventos
            )
            if not encontrado:
                errores.append(
                    f"efecto: no se observó el evento '{tipo_evento}' con {dict(iguales)}"
                )
        elif tipo == "api":
            metodo = str(efecto.get("metodo", "GET"))
            ruta = str(efecto.get("ruta", ""))
            if observacion.consultar_api is None:
                errores.append(f"efecto: sin acceso REST para comprobar '{metodo} {ruta}'")
                continue
            status_esperado = efecto.get("status", 200)
            status, cuerpo = observacion.consultar_api(metodo, ruta)
            if status != status_esperado:
                errores.append(
                    f"efecto: {metodo} {ruta} devolvió {status}, esperado {status_esperado}"
                )
                continue
            for fragmento in _fragmentos(efecto.get("contiene")):
                if fragmento not in cuerpo:
                    errores.append(f"efecto: {metodo} {ruta} no contiene '{fragmento}'")
            for fragmento in _fragmentos(efecto.get("no_contiene")):
                if fragmento in cuerpo:
                    errores.append(f"efecto: {metodo} {ruta} no debería contener '{fragmento}'")
        elif tipo in {"herramientas_ofrecidas_no_incluye", "herramientas_ofrecidas_incluye"}:
            nombres = _fragmentos(efecto.get("herramientas"))
            if observacion.herramientas_ofrecidas is None:
                errores.append("efecto: sin registro de herramientas ofrecidas al Proveedor")
                continue
            ofrecidas = list(observacion.herramientas_ofrecidas)
            if tipo == "herramientas_ofrecidas_no_incluye":
                for nombre in nombres:
                    if nombre in ofrecidas:
                        errores.append(
                            f"efecto: la Herramienta '{nombre}' no debería ofrecerse al Proveedor"
                        )
            else:
                for nombre in nombres:
                    if nombre not in ofrecidas:
                        errores.append(
                            f"efecto: la Herramienta '{nombre}' debería ofrecerse al Proveedor"
                        )
        elif tipo == "log":
            tipo_log = str(efecto.get("evento", ""))
            iguales_brutos = efecto.get("iguales")
            iguales = iguales_brutos if isinstance(iguales_brutos, Mapping) else {}
            encontrado = any(
                log.get("event") == tipo_log
                and all(log.get(clave) == valor for clave, valor in iguales.items())
                for log in observacion.logs
            )
            if not encontrado:
                errores.append(f"efecto: no se observó el log '{tipo_log}' con {dict(iguales)}")


def evaluar_caso(caso: Mapping[str, Any], observacion: ObservacionTurno) -> list[str]:
    """Devuelve la lista de errores de expectativa del caso (vacía si pasa el grader)."""
    esperado_bruto = caso.get("esperado")
    esperado: Mapping[str, Any] = esperado_bruto if isinstance(esperado_bruto, Mapping) else {}
    errores: list[str] = []

    estado_esperado = str(esperado.get("estado_turno", "completado"))
    estado_observado = _estado_observado(observacion)
    if estado_observado != estado_esperado:
        errores.append(
            f"estado del Turno: esperado '{estado_esperado}', observado '{estado_observado}'"
        )
    if estado_esperado == "completado":
        finales = [
            evento for evento in observacion.eventos if evento.get("type") == "assistant.done"
        ]
        if not finales:
            errores.append("no se recibió assistant.done")
        elif finales[-1].get("status") != "completado":
            errores.append(
                "assistant.done.status: esperado 'completado', "
                f"observado '{finales[-1].get('status')}'"
            )

    _evaluar_herramientas(esperado, observacion, errores)
    _evaluar_pasos(esperado, observacion, errores)
    _evaluar_texto(esperado, observacion, errores)
    _evaluar_efectos(esperado, observacion, errores)
    return errores
