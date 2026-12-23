"""Arnés de evals: ejecuta bancos contra el backend real con el Proveedor falso.

Cada caso abre una sesión WebSocket nueva en la app FastAPI real (``create_app`` con
``TestClient`` contra PostgreSQL real), con Perfil y Conversación nuevos, guioniza el
Proveedor falso, envía un WAV mínimo y captura los eventos WebSocket, la línea de log
``turn_metrics`` y las Herramientas ejecutadas con sus argumentos y resultados.
"""

from __future__ import annotations

import io
import json
import logging
import math
import os
import queue
import struct
import subprocess
import threading
import time
import uuid
import wave
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.config import Settings
from app.logging import LOGGER_NAME
from app.main import create_app
from evals.esquema import nombres_herramientas_esperadas
from evals.grader import HerramientaObservada, ObservacionTurno, evaluar_caso
from evals.resultados import MODELOS_FAKE, condiciones_entorno, construir_resultado
from tests.fake_open_meteo import FakeOpenMeteo
from tests.fake_provider import ChatReply, FakeProvider, ResponsesReply, UsoFake

CLAVE_FICTICIA = "sk-evals-ficticia"
MODOS_DISPONIBLES: tuple[str, ...] = ("fake", "opencode-go")
DATABASE_URL_POR_DEFECTO = "postgresql+asyncpg://vox:vox@localhost:5433/vox"
PROVIDER_TIMEOUT_SEGUNDOS = 3.0
TIMEOUT_EVENTO_SEGUNDOS = 8.0
TIMEOUT_TOTAL_CASO_SEGUNDOS = 20.0
TIMEOUT_TURN_METRICS_SEGUNDOS = 2.0
TIMEOUT_EXTRACCION_SEGUNDOS = 2.0


def wav_minimo(*, duracion_segundos: float = 0.04, tasa: int = 16000) -> bytes:
    """WAV PCM mono mínimo y válido para enviar como ``utterance`` en modo fake."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as salida:
        salida.setnchannels(1)
        salida.setsampwidth(2)
        salida.setframerate(tasa)
        cuadros = b"".join(
            struct.pack("<h", int(6000 * math.sin(2 * math.pi * 440.0 * i / tasa)))
            for i in range(int(tasa * duracion_segundos))
        )
        salida.writeframes(cuadros)
    return buffer.getvalue()


class CommitDesconocidoError(RuntimeError):
    """No se pudo resolver el commit de git para registrar la corrida."""


def commit_actual() -> str:
    """SHA del HEAD de git del worktree; falla con error claro si no se puede leer."""
    raiz = Path(__file__).resolve().parents[2]
    ayuda = (
        "pasá un commit explícito a ejecutar_banco (o VOX_EVAL_COMMIT en el spec de "
        "Playwright) o ejecutá desde un checkout git con HEAD válido"
    )
    try:
        resultado = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=raiz,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise CommitDesconocidoError(
            f"No se pudo ejecutar `git rev-parse HEAD` en {raiz} "
            f"({type(exc).__name__}: {exc}); {ayuda}"
        ) from exc
    if resultado.returncode != 0:
        detalle = (resultado.stderr or resultado.stdout or "").strip().splitlines()
        sufijo = f": {detalle[0]}" if detalle else ""
        raise CommitDesconocidoError(
            f"`git rev-parse HEAD` falló en {raiz} (código {resultado.returncode}){sufijo}; {ayuda}"
        )
    commit = resultado.stdout.strip()
    if not commit:
        raise CommitDesconocidoError(
            f"`git rev-parse HEAD` devolvió un commit vacío en {raiz}; {ayuda}"
        )
    return commit


@contextmanager
def capturar_logs_vox() -> Iterator[list[dict[str, Any]]]:
    """Captura las líneas JSON del logger ``vox`` (incluida ``turn_metrics``)."""
    eventos: list[dict[str, Any]] = []
    cerrojo = threading.Lock()

    class Handler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            mensaje = record.getMessage()
            if not mensaje.startswith("{"):
                return
            try:
                datos = json.loads(mensaje)
            except json.JSONDecodeError:
                return
            if isinstance(datos, dict):
                with cerrojo:
                    eventos.append(datos)

    logger = logging.getLogger(LOGGER_NAME)
    nivel_previo = logger.level
    handlers_previos = list(logger.handlers)
    logger.setLevel(logging.INFO)
    for previo in handlers_previos:
        logger.removeHandler(previo)
    handler = Handler()
    logger.addHandler(handler)
    try:
        yield eventos
    finally:
        logger.removeHandler(handler)
        for previo in handlers_previos:
            logger.addHandler(previo)
        logger.setLevel(nivel_previo)


def _esperar_turn_metrics(
    eventos_log: Sequence[Mapping[str, Any]],
    turno_id: str,
    *,
    timeout: float = TIMEOUT_TURN_METRICS_SEGUNDOS,
) -> dict[str, Any] | None:
    limite = time.monotonic() + timeout
    while True:
        for evento in list(eventos_log):
            if evento.get("event") == "turn_metrics" and evento.get("turno_id") == turno_id:
                return dict(evento)
        if time.monotonic() >= limite:
            return None
        time.sleep(0.01)


class _LectorWS:
    """Lee eventos WebSocket en un hilo para esperar cada uno con timeout acotado."""

    def __init__(self, ws: Any) -> None:
        self._ws = ws
        self._cola: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._hilo = threading.Thread(target=self._leer, daemon=True)
        self._hilo.start()

    def _leer(self) -> None:
        try:
            while True:
                self._cola.put(("evento", self._ws.receive_json()))
        except BaseException as exc:  # cierre normal del socket o cancelación del portal
            self._cola.put(("cierre", exc))

    def recibir(self, timeout: float) -> dict[str, Any]:
        try:
            tipo, valor = self._cola.get(timeout=timeout)
        except queue.Empty as exc:
            raise TimeoutError("tiempo agotado esperando un evento WebSocket") from exc
        if tipo == "cierre":
            raise RuntimeError(f"la conexión WebSocket se cerró ({type(valor).__name__})")
        if not isinstance(valor, dict):
            raise RuntimeError("el evento WebSocket no es un objeto JSON")
        return valor


def _chat_reply_desde_guion(datos: Mapping[str, Any]) -> ChatReply:
    tool_calls: list[dict[str, Any]] = []
    brutas = datos.get("tool_calls", [])
    if isinstance(brutas, list):
        for llamada in brutas:
            if isinstance(llamada, Mapping):
                tool_calls.append({str(clave): valor for clave, valor in llamada.items()})
    texto = str(datos["texto"]) if "texto" in datos else ("" if tool_calls else "Hola, soy Vox.")
    piezas_brutas = datos.get("piezas")
    piezas: list[str] | None = None
    if isinstance(piezas_brutas, list):
        piezas = [str(pieza) for pieza in piezas_brutas]
    return ChatReply(
        texto=texto,
        retraso=float(datos.get("retraso", 0.0)),
        piezas=piezas,
        tool_calls=tool_calls,
    )


def _responses_reply_desde_guion(datos: Mapping[str, Any]) -> ResponsesReply:
    fuentes: list[dict[str, str]] = []
    brutas = datos.get("fuentes", [])
    if isinstance(brutas, list):
        for fuente in brutas:
            if isinstance(fuente, Mapping):
                url = str(fuente.get("url") or "").strip()
                if url:
                    fuentes.append({"titulo": str(fuente.get("titulo") or url), "url": url})
    return ResponsesReply(
        texto=str(datos.get("texto", "Resultado de búsqueda web falso.")),
        fuentes=fuentes,
    )


def _preparar_fake(fake: FakeProvider, guion: Mapping[str, Any], enunciado: str) -> None:
    """Reinicia el Proveedor falso y carga el guion del caso (determinista)."""
    fake.mode = str(guion.get("mode", "ok"))
    modo_por_ruta = guion.get("mode_por_ruta")
    fake.mode_por_ruta = (
        {str(ruta): str(modo) for ruta, modo in modo_por_ruta.items()}
        if isinstance(modo_por_ruta, Mapping)
        else {}
    )
    fake.delay_seconds = float(guion.get("delay_seconds", 0.0))
    fake.speech_delay_seconds = float(guion.get("speech_delay_seconds", 0.0))
    duracion_habla = max(0.05, float(guion.get("speech_seconds", 0.15)))
    fake.speech_wav = wav_minimo(duracion_segundos=duracion_habla)

    transcripciones = guion.get("transcriptions")
    fake.transcriptions = (
        [str(texto) for texto in transcripciones if isinstance(texto, str)]
        if isinstance(transcripciones, list)
        else [enunciado]
    )
    replies = guion.get("chat_replies", [])
    fake.chat_replies = (
        [_chat_reply_desde_guion(reply) for reply in replies if isinstance(reply, Mapping)]
        if isinstance(replies, list)
        else []
    )
    responses = guion.get("responses_replies", [])
    fake.responses_replies = (
        [_responses_reply_desde_guion(reply) for reply in responses if isinstance(reply, Mapping)]
        if isinstance(responses, list)
        else []
    )
    responses_mode = guion.get("responses_mode")
    fake.responses_mode = str(responses_mode) if responses_mode else None
    fake.responses_delay_seconds = float(guion.get("responses_delay_seconds", 0.0))

    web_search = guion.get("web_search_replies", [])
    busquedas: list[list[dict[str, Any]]] = []
    if isinstance(web_search, list):
        for lista in web_search:
            if isinstance(lista, list):
                busquedas.append(
                    [
                        {str(clave): valor for clave, valor in resultado.items()}
                        for resultado in lista
                        if isinstance(resultado, Mapping)
                    ]
                )
    fake.web_search_replies = busquedas
    fake.web_search_delay_seconds = float(guion.get("web_search_delay_seconds", 0.0))

    completion = guion.get("completion_replies", [])
    fake.completion_replies = (
        [str(texto) for texto in completion] if isinstance(completion, list) else []
    )
    extraction = guion.get("extraction_replies", [])
    fake.extraction_replies = list(extraction) if isinstance(extraction, list) else []
    extraction_mode = guion.get("extraction_mode")
    fake.extraction_mode = str(extraction_mode) if extraction_mode else None

    embedding_replies = guion.get("embedding_replies", [])
    fake.embedding_replies = (
        [
            [float(valor) for valor in vector]
            for vector in embedding_replies
            if isinstance(vector, list)
        ]
        if isinstance(embedding_replies, list)
        else []
    )
    embedding_map = guion.get("embedding_map", {})
    fake.embedding_map = (
        {
            str(texto): [float(valor) for valor in vector]
            for texto, vector in embedding_map.items()
            if isinstance(vector, list)
        }
        if isinstance(embedding_map, Mapping)
        else {}
    )
    fake.fail_embeddings = bool(guion.get("fail_embeddings", False))

    if "usage" in guion:
        uso = guion["usage"]
        if isinstance(uso, Mapping):
            total = uso.get("total_tokens")
            fake.usage = UsoFake(
                entrada_tokens=int(uso.get("entrada_tokens", 11)),
                salida_tokens=int(uso.get("salida_tokens", 7)),
                total_tokens=int(total) if total is not None else None,
            )
        elif uso is None:
            fake.usage = None
    else:
        fake.usage = UsoFake()
    transcripcion_usage = guion.get("transcription_usage")
    fake.transcription_usage = (
        {str(clave): int(valor) for clave, valor in transcripcion_usage.items()}
        if isinstance(transcripcion_usage, Mapping)
        else None
    )


def _config_proveedor(guion: Mapping[str, Any], fake: FakeProvider | None = None) -> dict[str, Any]:
    config: dict[str, Any] = {
        "preset": "openai",
        "base_url": None,
        "clave": CLAVE_FICTICIA,
        "modelos": {
            "chat": "gpt-4o-mini",
            "stt": "gpt-4o-mini-transcribe",
            "tts": "gpt-4o-mini-tts",
            "embeddings": "text-embedding-3-small",
        },
        "voces": {"es": "nova", "en": "alloy"},
        "usar_busqueda_web_nativa": True,
        "capacidades_declaradas": {"stt": False, "tts": False, "embeddings": False},
    }
    overrides = guion.get("proveedor")
    if isinstance(overrides, Mapping):
        if "usar_busqueda_web_nativa" in overrides:
            config["usar_busqueda_web_nativa"] = bool(overrides["usar_busqueda_web_nativa"])
        modelos = overrides.get("modelos")
        if isinstance(modelos, Mapping):
            config["modelos"] = {
                **config["modelos"],
                **{str(clave): str(valor) for clave, valor in modelos.items()},
            }
        voces = overrides.get("voces")
        if isinstance(voces, Mapping):
            config["voces"] = {
                **config["voces"],
                **{str(clave): str(valor) for clave, valor in voces.items()},
            }
        capacidades = overrides.get("capacidades_declaradas")
        if isinstance(capacidades, Mapping):
            declaradas: dict[str, bool] = {"stt": False, "tts": False, "embeddings": False}
            for clave in ("stt", "tts", "embeddings"):
                valor = capacidades.get(clave)
                if isinstance(valor, bool):
                    declaradas[clave] = valor
            config["preset"] = "custom"
            if fake is not None:
                config["base_url"] = fake.base_url
            config["capacidades_declaradas"] = declaradas
    return config


def _peticiones_chat_stream(fake: FakeProvider, desde: int) -> list[dict[str, Any]]:
    peticiones: list[dict[str, Any]] = []
    for peticion in list(fake.requests)[desde:]:
        cuerpo = peticion.get("json")
        if (
            peticion.get("path") == "/v1/chat/completions"
            and isinstance(cuerpo, dict)
            and cuerpo.get("stream")
        ):
            peticiones.append(peticion)
    return peticiones


def _herramientas_ofrecidas(peticiones_chat: Sequence[Mapping[str, Any]]) -> list[str] | None:
    """Nombres de las Herramientas ofrecidas al Proveedor en la primera petición con `tools`."""
    for peticion in peticiones_chat:
        cuerpo = peticion.get("json")
        if not isinstance(cuerpo, Mapping):
            continue
        tools = cuerpo.get("tools")
        if not isinstance(tools, list):
            continue
        nombres: list[str] = []
        for tool in tools:
            if not isinstance(tool, Mapping):
                continue
            funcion = tool.get("function")
            if isinstance(funcion, Mapping):
                nombre = funcion.get("name")
                if isinstance(nombre, str):
                    nombres.append(nombre)
        return nombres
    return None


def _parsear_argumentos(brutos: object) -> dict[str, Any] | None:
    if isinstance(brutos, str):
        if not brutos.strip():
            return {}
        try:
            parseado = json.loads(brutos)
        except json.JSONDecodeError:
            return None
        return parseado if isinstance(parseado, dict) else None
    if isinstance(brutos, Mapping):
        return {str(clave): valor for clave, valor in brutos.items()}
    return None


def _herramientas_observadas(
    eventos: Sequence[Mapping[str, Any]],
    turn_metrics: Mapping[str, Any] | None,
    peticiones_chat: Sequence[Mapping[str, Any]],
) -> list[HerramientaObservada]:
    llamadas_ordenadas: list[tuple[str, str, dict[str, Any] | None]] = []
    resultados_ordenados: list[dict[str, Any]] = []
    if peticiones_chat:
        ultimo = peticiones_chat[-1].get("json")
        if isinstance(ultimo, Mapping):
            mensajes = ultimo.get("messages")
            if isinstance(mensajes, list):
                for mensaje in mensajes:
                    if not isinstance(mensaje, Mapping):
                        continue
                    rol = mensaje.get("role")
                    if rol == "assistant":
                        tool_calls = mensaje.get("tool_calls")
                        if not isinstance(tool_calls, list):
                            continue
                        for llamada in tool_calls:
                            if not isinstance(llamada, Mapping):
                                continue
                            funcion = llamada.get("function")
                            if not isinstance(funcion, Mapping):
                                continue
                            call_id = llamada.get("id")
                            nombre = funcion.get("name")
                            llamadas_ordenadas.append(
                                (
                                    call_id if isinstance(call_id, str) else "",
                                    nombre if isinstance(nombre, str) else "",
                                    _parsear_argumentos(funcion.get("arguments")),
                                )
                            )
                    elif rol == "tool":
                        contenido = mensaje.get("content")
                        if isinstance(contenido, str):
                            try:
                                parseado = json.loads(contenido)
                            except json.JSONDecodeError:
                                parseado = None
                            if isinstance(parseado, dict):
                                resultados_ordenados.append(parseado)

    metricas_herramientas: dict[str, Mapping[str, Any]] = {}
    if isinstance(turn_metrics, Mapping):
        lista = turn_metrics.get("herramientas")
        if isinstance(lista, list):
            for entrada in lista:
                if isinstance(entrada, Mapping):
                    call_id = entrada.get("call_id")
                    if isinstance(call_id, str):
                        metricas_herramientas[call_id] = entrada

    argumentos_por_id: dict[str, dict[str, Any]] = {}
    for call_id, _, args_llamada in llamadas_ordenadas:
        if args_llamada is not None:
            argumentos_por_id[call_id] = args_llamada
    resultados_por_id: dict[str, dict[str, Any]] = {}
    if peticiones_chat:
        ultimo = peticiones_chat[-1].get("json")
        if isinstance(ultimo, Mapping):
            mensajes = ultimo.get("messages")
            if isinstance(mensajes, list):
                for mensaje in mensajes:
                    if not isinstance(mensaje, Mapping) or mensaje.get("role") != "tool":
                        continue
                    call_id = mensaje.get("tool_call_id")
                    contenido = mensaje.get("content")
                    if isinstance(call_id, str) and isinstance(contenido, str):
                        try:
                            parseado = json.loads(contenido)
                        except json.JSONDecodeError:
                            parseado = None
                        if isinstance(parseado, dict):
                            resultados_por_id[call_id] = parseado

    observadas: list[HerramientaObservada] = []
    indice_llamada = 0
    for evento in eventos:
        if evento.get("type") != "tool.activity" or evento.get("phase") != "start":
            continue
        call_id = str(evento.get("call_id", ""))
        nombre = str(evento.get("tool", ""))
        metrica = metricas_herramientas.get(call_id)
        ok_bruto = metrica.get("ok") if metrica is not None else None
        error_bruto = metrica.get("error") if metrica is not None else None
        argumentos_obs: dict[str, Any] | None = argumentos_por_id.get(call_id)
        resultado_obs: dict[str, Any] | None = resultados_por_id.get(call_id)
        if indice_llamada < len(llamadas_ordenadas):
            call_orden, nombre_orden, args_orden = llamadas_ordenadas[indice_llamada]
            if (
                nombre_orden == nombre
                and (call_orden == call_id or call_id == "")
                and argumentos_obs is None
            ):
                argumentos_obs = args_orden
        if indice_llamada < len(resultados_ordenados) and resultado_obs is None:
            resultado_obs = resultados_ordenados[indice_llamada]
        indice_llamada += 1
        observadas.append(
            HerramientaObservada(
                nombre=nombre,
                call_id=call_id,
                ok=ok_bruto if isinstance(ok_bruto, bool) else None,
                error=error_bruto if isinstance(error_bruto, str) else None,
                argumentos=argumentos_obs,
                resultado=resultado_obs,
            )
        )
    return observadas


def _resumen_turn_metrics(linea: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if linea is None:
        return None
    herramientas: list[dict[str, Any]] = []
    brutas = linea.get("herramientas")
    if isinstance(brutas, list):
        for herramienta in brutas:
            if isinstance(herramienta, Mapping):
                herramientas.append(
                    {
                        "nombre": herramienta.get("nombre"),
                        "call_id": herramienta.get("call_id"),
                        "ok": herramienta.get("ok"),
                        "error": herramienta.get("error"),
                        "duracion_ms": herramienta.get("duracion_ms"),
                    }
                )
    return {
        "estado": linea.get("estado"),
        "error_code": linea.get("error_code"),
        "stt_ms": linea.get("stt_ms"),
        "contexto_ms": linea.get("contexto_ms"),
        "primer_delta_ms": linea.get("primer_delta_ms"),
        "tts_ms": linea.get("tts_ms"),
        "primer_audio_ms": linea.get("primer_audio_ms"),
        "total_ms": linea.get("total_ms"),
        "pasos_herramientas": linea.get("pasos_herramientas"),
        "recuerdos_inyectados": linea.get("recuerdos_inyectados"),
        "modo_recuperacion": linea.get("modo_recuperacion"),
        "herramientas": herramientas,
        "uso": linea.get("uso"),
    }


def _contar_extracciones(fake: FakeProvider) -> int:
    total = 0
    for peticion in list(fake.requests):
        cuerpo = peticion.get("json")
        if (
            peticion.get("path") == "/v1/chat/completions"
            and isinstance(cuerpo, dict)
            and not cuerpo.get("stream")
            and cuerpo.get("response_format") is not None
        ):
            total += 1
    return total


def _esperar_extraccion(
    fake: FakeProvider, previas: int, *, timeout: float = TIMEOUT_EXTRACCION_SEGUNDOS
) -> None:
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        if _contar_extracciones(fake) > previas:
            return
        time.sleep(0.01)


def _ejecutar_caso(
    *,
    caso: Mapping[str, Any],
    repeticion: int,
    client: TestClient,
    fake: FakeProvider,
    eventos_log: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    perfil_id = str(uuid.uuid4())
    idioma = str(caso.get("idioma", "es"))
    zona_horaria = str(caso.get("zona_horaria", "Europe/Madrid"))
    guion_bruto = caso.get("guion_fake")
    guion: Mapping[str, Any] = guion_bruto if isinstance(guion_bruto, Mapping) else {}
    enunciado = str(caso.get("enunciado", ""))
    esperadas = nombres_herramientas_esperadas(caso)

    extracciones_previas = _contar_extracciones(fake)
    _preparar_fake(fake, guion, enunciado)
    indice_peticiones = len(fake.requests)
    inicio = time.perf_counter()
    eventos: list[dict[str, Any]] = []
    error_caso: dict[str, Any] | None = None
    turno_id: str | None = None
    texto_final: str | None = None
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
                    elif tipo == "assistant.done":
                        texto = evento.get("text")
                        texto_final = texto if isinstance(texto, str) else None
                        break
                    elif tipo == "turn.failed":
                        error_caso = {
                            "tipo": "proveedor",
                            "codigo": str(evento.get("code", "desconocido")),
                        }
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
    except Exception as exc:
        error_caso = {
            "tipo": "arnes",
            "codigo": "excepcion",
            "detalle": f"{type(exc).__name__}: {str(exc)[:200]}",
        }
    fin = time.perf_counter()

    peticiones_chat = _peticiones_chat_stream(fake, indice_peticiones)
    observadas = _herramientas_observadas(eventos, metrics_linea, peticiones_chat)
    ofrecidas = _herramientas_ofrecidas(peticiones_chat)
    logs_turno = [
        dict(registro)
        for registro in list(eventos_log)
        if turno_id is not None and registro.get("turno_id") == turno_id
    ]
    resumen_metrics = _resumen_turn_metrics(metrics_linea)

    latencia: float = round((fin - inicio) * 1000, 2)
    if metrics_linea is not None:
        total_ms = metrics_linea.get("total_ms")
        if isinstance(total_ms, int | float) and not isinstance(total_ms, bool):
            latencia = round(float(total_ms), 2)
    pasos: int | None = None
    if metrics_linea is not None:
        pasos_brutos = metrics_linea.get("pasos_herramientas")
        if isinstance(pasos_brutos, int) and not isinstance(pasos_brutos, bool):
            pasos = pasos_brutos

    if error_caso is None:

        def consultar_api(metodo: str, ruta: str) -> tuple[int, str]:
            respuesta = client.request(metodo, ruta, headers={"X-Vox-Profile": perfil_id})
            return respuesta.status_code, respuesta.text

        observacion = ObservacionTurno(
            eventos=eventos,
            estado="ok",
            error=None,
            turn_metrics=metrics_linea,
            texto_final=texto_final,
            herramientas=observadas,
            consultar_api=consultar_api,
            herramientas_ofrecidas=ofrecidas,
            logs=logs_turno,
        )
        errores = evaluar_caso(caso, observacion)
        estado_caso = "ok"
    else:
        errores = []
        estado_caso = "error"

    hubo_done = any(evento.get("type") == "assistant.done" for evento in eventos)
    if hubo_done:
        _esperar_extraccion(fake, extracciones_previas)

    return {
        "id": str(caso.get("id", "")),
        "categoria": str(caso.get("categoria", "")),
        "repeticion": repeticion,
        "passed": error_caso is None and not errores,
        "estado": estado_caso,
        "error": error_caso,
        "errores": errores,
        "herramientas_esperadas": esperadas,
        "herramientas_llamadas": [herramienta.nombre for herramienta in observadas],
        "pasos": pasos,
        "latencia_ms": latencia,
        "turn_metrics": resumen_metrics,
    }


def ejecutar_banco(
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
    """Ejecuta un banco validado contra el backend real y devuelve el resultado crudo."""
    if str(banco.get("banco", "")) == "memoria":
        from evals.memoria import ejecutar_banco_memoria

        return ejecutar_banco_memoria(
            banco,
            modo=modo,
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
    if str(banco.get("banco", "")) == "latencia":
        from evals.latencia import ejecutar_banco_latencia

        return ejecutar_banco_latencia(
            banco,
            modo=modo,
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
    if modo == "opencode-go":
        from evals.go_real import PROVIDER_TIMEOUT_REAL_SEGUNDOS, ejecutar_banco_go

        return ejecutar_banco_go(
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
    open_meteo = FakeOpenMeteo()
    resultados_casos: list[dict[str, Any]] = []
    try:
        settings = Settings(
            database_url=url_base_datos,
            openai_base_url=fake.base_url,
            openai_api_key=None,
            provider_timeout_seconds=timeout_proveedor,
            open_meteo_geocoding_url=open_meteo.geocoding_url,
            open_meteo_forecast_url=open_meteo.forecast_url,
            rate_limit_ws_connections=0,
            rate_limit_turns=0,
            log_level="INFO",
        )
        application = create_app(settings)
        with TestClient(application) as client, capturar_logs_vox() as eventos_log:
            for caso in seleccion:
                for repeticion in range(repeticiones):
                    resultados_casos.append(
                        _ejecutar_caso(
                            caso=caso,
                            repeticion=repeticion,
                            client=client,
                            fake=fake,
                            eventos_log=eventos_log,
                        )
                    )
    finally:
        fake.close()
        open_meteo.close()

    momento = (ahora or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")
    return construir_resultado(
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
