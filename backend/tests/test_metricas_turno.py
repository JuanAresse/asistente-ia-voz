import base64
import json
import logging
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import create_engine, create_sessionmaker
from app.logging import LOGGER_NAME
from app.main import create_app
from app.models import Perfil
from app.observability.metricas import MetricasTurno
from app.providers.config import CapacidadesProveedor, ModelosProveedor, VocesProveedor
from app.providers.runtime import (
    ProveedorResuelto,
    completar_chat,
    completar_chat_estructurado,
    crear_embeddings,
    sintetizar,
    transcribir,
)
from app.services.turnos import SesionConversacion
from app.tools import crear_registro
from tests.fake_provider import ChatReply, FakeProvider
from tests.helpers import DATABASE_URL

CLAVE_METRICAS = "sk-metricas-secreta-42"
TEXTO_USUARIO_1 = "texto-privado-del-usuario-uno-7a1"
TEXTO_USUARIO_2 = "texto-privado-del-usuario-dos-9c3"
TEXTO_ASISTENTE_1 = "respuesta-privada-de-vox-uno-4b2"
TEXTO_ASISTENTE_2 = "respuesta-privada-de-vox-dos-8d5"
CONTENIDO_RECUERDO = "recuerdo-privado-del-perfil-6e4"
AUDIO_PRIVADO = b"audio-privado-marcador-3f8"


def config_proveedor() -> dict[str, Any]:
    return {
        "preset": "openai",
        "base_url": None,
        "clave": CLAVE_METRICAS,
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


@pytest.fixture
def fake() -> Iterator[FakeProvider]:
    proveedor = FakeProvider()
    yield proveedor
    proveedor.close()


@contextmanager
def cliente_ws(fake: FakeProvider, **overrides: Any) -> Iterator[TestClient]:
    opciones: dict[str, Any] = {
        "database_url": DATABASE_URL,
        "openai_base_url": fake.base_url,
        "openai_api_key": None,
        "provider_timeout_seconds": 3.0,
    }
    opciones.update(overrides)
    app = create_app(Settings(**opciones))
    with TestClient(app) as client:
        yield client


@contextmanager
def capturar_eventos_log() -> Iterator[list[dict[str, Any]]]:
    eventos: list[dict[str, Any]] = []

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
                eventos.append(datos)

    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.INFO)
    handler = Handler()
    logger.addHandler(handler)
    try:
        yield eventos
    finally:
        logger.removeHandler(handler)


def iniciar_sesion(
    ws: Any,
    *,
    perfil_id: str | None = None,
    conversacion_id: str | None = None,
) -> dict[str, Any]:
    ws.send_json(
        {
            "type": "session.init",
            "perfil_id": perfil_id or str(uuid.uuid4()),
            "idioma": "es",
            "zona_horaria": "Europe/Madrid",
            "conversacion_id": conversacion_id,
            "proveedor": config_proveedor(),
        }
    )
    respuesta: dict[str, Any] = ws.receive_json()
    assert respuesta["type"] == "session.ready"
    return respuesta


def enviar_audio(ws: Any, audio: bytes = AUDIO_PRIVADO) -> None:
    ws.send_json({"type": "utterance", "mime": "audio/webm", "modo": "pulsar_para_hablar"})
    ws.send_bytes(audio)


def recibir_hasta(ws: Any, tipo_final: str) -> list[dict[str, Any]]:
    eventos: list[dict[str, Any]] = []
    while True:
        evento: dict[str, Any] = ws.receive_json()
        eventos.append(evento)
        if evento["type"] == tipo_final:
            return eventos


def esperar(condicion: Callable[[], bool], descripcion: str, timeout: float = 5.0) -> None:
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        if condicion():
            return
        time.sleep(0.01)
    raise AssertionError(f"Tiempo agotado esperando: {descripcion}")


def metricas_del_turno(
    eventos_log: list[dict[str, Any]], turno_id: str, *, timeout: float = 5.0
) -> dict[str, Any]:
    def encontradas() -> list[dict[str, Any]]:
        return [
            evento
            for evento in eventos_log
            if evento.get("event") == "turn_metrics" and evento.get("turno_id") == turno_id
        ]

    esperar(lambda: len(encontradas()) == 1, f"línea turn_metrics de {turno_id}", timeout)
    return encontradas()[0]


def peticiones_chat_stream(fake: FakeProvider) -> list[dict[str, Any]]:
    return [
        peticion
        for peticion in fake.peticiones("/v1/chat/completions")
        if isinstance(peticion.get("json"), dict) and peticion["json"].get("stream")
    ]


def extracciones(fake: FakeProvider) -> list[dict[str, Any]]:
    return [
        peticion
        for peticion in fake.peticiones("/v1/chat/completions")
        if isinstance(peticion.get("json"), dict)
        and not peticion["json"].get("stream")
        and peticion["json"].get("response_format") is not None
    ]


def camino_de_marcas(linea: dict[str, Any]) -> list[str]:
    return [
        "t_audio_recibido",
        "t_stt_fin",
        "t_contexto_fin",
        "t_primer_delta_llm",
        "t_tts_inicio",
        "t_tts_listo",
        "t_primer_audio",
        "t_fin",
    ]


def test_turno_normal_emite_turn_metrics_con_etapas_duraciones_y_uso(
    fake: FakeProvider,
) -> None:
    fake.transcriptions.append("hola")
    fake.chat_replies.append(ChatReply(texto="Hola, soy Vox. ¿En qué puedo ayudarte?"))

    with (
        cliente_ws(fake) as client,
        client.websocket_connect("/ws/conversation") as ws,
        capturar_eventos_log() as eventos_log,
    ):
        lista = iniciar_sesion(ws)
        assert lista["type"] == "session.ready"
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        turno_id = eventos[0]["turno_id"]
        conversacion_id = eventos[0]["conversacion_id"]

        linea = metricas_del_turno(eventos_log, turno_id)

    assert linea["connection_id"]
    assert linea["perfil_id"]
    assert linea["conversacion_id"] == conversacion_id
    assert linea["estado"] == "completado"
    assert linea["error_code"] is None

    for campo in camino_de_marcas(linea):
        assert isinstance(linea[campo], (int, float)), campo
    assert linea["t_audio_recibido"] == 0.0
    marcas = [linea[campo] for campo in camino_de_marcas(linea)]
    assert marcas == sorted(marcas)

    for campo in (
        "stt_ms",
        "contexto_ms",
        "primer_delta_ms",
        "tts_ms",
        "primer_audio_ms",
        "total_ms",
    ):
        assert isinstance(linea[campo], (int, float)) and linea[campo] >= 0, campo
    assert linea["stt_ms"] == pytest.approx(
        linea["t_stt_fin"] - linea["t_audio_recibido"], abs=0.01
    )
    assert linea["contexto_ms"] == pytest.approx(
        linea["t_contexto_fin"] - linea["t_stt_fin"], abs=0.01
    )
    assert linea["primer_delta_ms"] == pytest.approx(
        linea["t_primer_delta_llm"] - linea["t_contexto_fin"], abs=0.01
    )
    assert linea["tts_ms"] == pytest.approx(linea["t_tts_listo"] - linea["t_tts_inicio"], abs=0.01)
    assert linea["primer_audio_ms"] == pytest.approx(
        linea["t_primer_audio"] - linea["t_audio_recibido"], abs=0.01
    )
    assert linea["total_ms"] == pytest.approx(linea["t_fin"] - linea["t_audio_recibido"], abs=0.01)

    assert linea["pasos_herramientas"] == 1
    assert linea["herramientas"] == []
    assert linea["recuerdos_inyectados"] == 0
    assert linea["modo_recuperacion"] == "fallback"

    uso = linea["uso"]
    assert uso["disponible"] is True
    assert uso["entrada_tokens"] == 12
    assert uso["salida_tokens"] == 7
    assert uso["total_tokens"] == 19
    assert uso["llamadas"] == 5
    assert uso["llamadas_con_uso"] == 2
    assert uso["por_operacion"]["chat"] == {
        "llamadas": 1,
        "llamadas_con_uso": 1,
        "entrada_tokens": 11,
        "salida_tokens": 7,
        "total_tokens": 18,
    }
    assert uso["por_operacion"]["embeddings"] == {
        "llamadas": 1,
        "llamadas_con_uso": 1,
        "entrada_tokens": 1,
        "salida_tokens": None,
        "total_tokens": 1,
    }
    assert uso["por_operacion"]["stt"]["llamadas"] == 1
    assert uso["por_operacion"]["stt"]["entrada_tokens"] is None
    assert uso["por_operacion"]["tts"]["llamadas"] == 2
    assert uso["por_operacion"]["tts"]["entrada_tokens"] is None

    chats = peticiones_chat_stream(fake)
    assert len(chats) == 1
    assert chats[0]["json"]["stream_options"] == {"include_usage": True}


def test_turno_con_herramienta_registra_herramientas_pasos_y_uso_acumulado(
    fake: FakeProvider,
) -> None:
    fake.transcriptions.append("¿qué hora es?")
    fake.chat_replies.extend(
        [
            ChatReply(
                texto="",
                tool_calls=[{"id": "call_hora", "name": "hora_fecha", "arguments": {}}],
            ),
            ChatReply(texto="Son las doce."),
        ]
    )

    with (
        cliente_ws(fake) as client,
        client.websocket_connect("/ws/conversation") as ws,
        capturar_eventos_log() as eventos_log,
    ):
        iniciar_sesion(ws)
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        turno_id = eventos[0]["turno_id"]
        linea = metricas_del_turno(eventos_log, turno_id)

    assert linea["estado"] == "completado"
    assert linea["pasos_herramientas"] == 2
    assert len(linea["herramientas"]) == 1
    herramienta = linea["herramientas"][0]
    assert herramienta["nombre"] == "hora_fecha"
    assert herramienta["call_id"] == "call_hora"
    assert herramienta["ok"] is True
    assert herramienta["error"] is None
    assert herramienta["t_inicio"] >= linea["t_contexto_fin"]
    assert herramienta["t_fin"] >= herramienta["t_inicio"]
    assert herramienta["duracion_ms"] == pytest.approx(
        herramienta["t_fin"] - herramienta["t_inicio"], abs=0.01
    )

    uso = linea["uso"]
    assert uso["disponible"] is True
    assert uso["llamadas"] == 5
    assert uso["llamadas_con_uso"] == 3
    assert uso["entrada_tokens"] == 23
    assert uso["salida_tokens"] == 14
    assert uso["total_tokens"] == 37
    assert uso["por_operacion"]["embeddings"]["entrada_tokens"] == 1
    assert uso["por_operacion"]["chat"]["llamadas"] == 2
    assert uso["por_operacion"]["chat"]["llamadas_con_uso"] == 2
    assert uso["por_operacion"]["chat"]["entrada_tokens"] == 22
    assert uso["por_operacion"]["chat"]["salida_tokens"] == 14
    assert uso["por_operacion"]["chat"]["total_tokens"] == 36

    chats = peticiones_chat_stream(fake)
    assert len(chats) == 2
    nombres_ofrecidos = [tool["function"]["name"] for tool in chats[0]["json"]["tools"]]
    assert "hora_fecha" in nombres_ofrecidos
    assert "recuerdo" in nombres_ofrecidos
    assert "buscar_web" in nombres_ofrecidos


def test_turno_interrumpido_emite_turn_metrics_con_estado_y_etapas_parciales(
    fake: FakeProvider,
) -> None:
    fake.transcriptions.append("cuéntame algo")
    fake.chat_replies.append(ChatReply(texto="Uno dos tres cuatro cinco", retraso=0.1))

    with (
        cliente_ws(fake) as client,
        client.websocket_connect("/ws/conversation") as ws,
        capturar_eventos_log() as eventos_log,
    ):
        iniciar_sesion(ws)
        enviar_audio(ws)
        while True:
            evento = ws.receive_json()
            if evento["type"] == "assistant.delta":
                break
        ws.send_json({"type": "cancel", "turno_id": evento["turno_id"]})
        while True:
            evento = ws.receive_json()
            if evento["type"] == "assistant.done":
                break
        assert evento["status"] == "interrumpido"
        turno_id = evento["turno_id"]
        linea = metricas_del_turno(eventos_log, turno_id)

    assert linea["estado"] == "interrumpido"
    assert linea["error_code"] is None
    for campo in (
        "t_audio_recibido",
        "t_stt_fin",
        "t_contexto_fin",
        "t_primer_delta_llm",
        "t_fin",
    ):
        assert isinstance(linea[campo], (int, float)), campo
    for campo in (
        "t_tts_inicio",
        "t_tts_listo",
        "t_primer_audio",
        "tts_ms",
        "primer_audio_ms",
    ):
        assert linea[campo] is None, campo
    assert isinstance(linea["stt_ms"], (int, float))
    assert isinstance(linea["contexto_ms"], (int, float))
    assert isinstance(linea["primer_delta_ms"], (int, float))
    assert isinstance(linea["total_ms"], (int, float))
    assert linea["herramientas"] == []
    uso = linea["uso"]
    assert uso["por_operacion"]["chat"] == {
        "llamadas": 1,
        "llamadas_con_uso": 0,
        "entrada_tokens": None,
        "salida_tokens": None,
        "total_tokens": None,
    }
    assert uso["por_operacion"]["embeddings"]["entrada_tokens"] == 1
    assert uso["salida_tokens"] is None
    assert uso["total_tokens"] == 1
    assert uso["llamadas_con_uso"] == 1


def test_turno_fallido_antes_de_stt_emite_turn_metrics_con_error(fake: FakeProvider) -> None:
    fake.mode = "401"

    with (
        cliente_ws(fake) as client,
        client.websocket_connect("/ws/conversation") as ws,
        capturar_eventos_log() as eventos_log,
    ):
        iniciar_sesion(ws)
        enviar_audio(ws)
        aceptado = ws.receive_json()
        assert aceptado["type"] == "turn.accepted"
        fallo = ws.receive_json()
        assert fallo["type"] == "turn.failed"
        assert fallo["code"] == "clave_invalida"
        linea = metricas_del_turno(eventos_log, aceptado["turno_id"])

    assert linea["estado"] == "fallido"
    assert linea["error_code"] == "clave_invalida"
    for campo in (
        "t_stt_fin",
        "t_contexto_fin",
        "t_primer_delta_llm",
        "t_tts_inicio",
        "t_tts_listo",
        "t_primer_audio",
        "stt_ms",
        "contexto_ms",
        "primer_delta_ms",
        "tts_ms",
        "primer_audio_ms",
    ):
        assert linea[campo] is None, campo
    assert isinstance(linea["t_fin"], (int, float))
    assert isinstance(linea["total_ms"], (int, float))
    assert linea["pasos_herramientas"] == 0
    assert linea["herramientas"] == []
    assert linea["recuerdos_inyectados"] == 0
    assert linea["modo_recuperacion"] == "ninguna"
    assert linea["uso"] == {
        "disponible": False,
        "llamadas": 0,
        "llamadas_con_uso": 0,
        "entrada_tokens": None,
        "salida_tokens": None,
        "total_tokens": None,
        "por_operacion": {},
    }


@pytest.mark.parametrize(
    ("escenario", "error_code"),
    [
        ("stt_error", "clave_invalida"),
        ("sin_voz", "sin_voz"),
        ("chat_error", "clave_invalida"),
    ],
)
async def test_fallo_al_emitir_turn_failed_conserva_turn_metrics_del_turno_fallido(
    fake: FakeProvider, escenario: str, error_code: str
) -> None:
    if escenario == "stt_error":
        fake.mode = "401"
    elif escenario == "sin_voz":
        fake.transcriptions.append("   ")
    else:
        fake.transcriptions.append("hola")
        fake.mode_por_ruta = {"/v1/chat/completions": "401"}

    proveedor = ProveedorResuelto(
        base_url=fake.base_url,
        clave=CLAVE_METRICAS,
        modelos=ModelosProveedor(
            chat="gpt-4o-mini",
            stt="gpt-4o-mini-transcribe",
            tts="gpt-4o-mini-tts",
            embeddings="text-embedding-3-small",
        ),
        voces=VocesProveedor(es="nova", en="alloy"),
        capacidades=CapacidadesProveedor(
            chat=True, stt=True, tts=True, embeddings=True, busqueda_web_nativa=False
        ),
        dimensiones_embeddings=8,
    )
    engine = create_engine(DATABASE_URL)
    maker = create_sessionmaker(engine)
    try:
        perfil_id = uuid.uuid4()
        async with maker() as session:
            session.add(Perfil(id=perfil_id, idioma_preferido="es"))
            await session.commit()
        sesion = SesionConversacion(
            sessionmaker=maker,
            perfil_id=perfil_id,
            idioma="es",
            zona_horaria="Europe/Madrid",
            proveedor=proveedor,
            registro=crear_registro(
                open_meteo_geocoding_url="http://127.0.0.1:1/geocoding",
                open_meteo_forecast_url="http://127.0.0.1:1/forecast",
                busqueda_web_nativa=False,
            ),
            conexion_id="conn-fallo-aviso",
            timeout_seconds=3.0,
        )
        await sesion.asegurar_conversacion()
        turno_id = uuid.uuid4()
        recibidos: list[dict[str, Any]] = []

        async def emitir_que_corta_al_fallar(evento: dict[str, object]) -> None:
            recibidos.append(dict(evento))
            if evento.get("type") == "turn.failed":
                raise RuntimeError("WebSocket desconectado al notificar turn.failed")

        with capturar_eventos_log() as eventos_log:
            await sesion.procesar_audio(
                turno_id=turno_id,
                audio=AUDIO_PRIVADO,
                mime="audio/webm",
                emitir=emitir_que_corta_al_fallar,
            )

        assert recibidos[-1]["type"] == "turn.failed"
        assert recibidos[-1]["code"] == error_code
        lineas = [
            evento
            for evento in eventos_log
            if evento.get("event") == "turn_metrics" and evento.get("turno_id") == str(turno_id)
        ]
        assert len(lineas) == 1
        linea = lineas[0]
        assert linea["estado"] == "fallido"
        assert linea["error_code"] == error_code
        assert isinstance(linea["total_ms"], (int, float))
    finally:
        await engine.dispose()


def test_proveedor_sin_uso_deja_los_campos_de_uso_en_null(fake: FakeProvider) -> None:
    fake.usage = None
    fake.transcriptions.append("hola")
    fake.chat_replies.append(ChatReply(texto="Hola."))

    with (
        cliente_ws(fake) as client,
        client.websocket_connect("/ws/conversation") as ws,
        capturar_eventos_log() as eventos_log,
    ):
        iniciar_sesion(ws)
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        turno_id = eventos[0]["turno_id"]
        linea = metricas_del_turno(eventos_log, turno_id)

    uso = linea["uso"]
    assert uso["disponible"] is False
    assert uso["llamadas"] == 4
    assert uso["llamadas_con_uso"] == 0
    assert uso["entrada_tokens"] is None
    assert uso["salida_tokens"] is None
    assert uso["total_tokens"] is None
    for operacion in ("chat", "stt", "tts", "embeddings"):
        registro = uso["por_operacion"][operacion]
        assert registro["llamadas"] >= 1
        assert registro["llamadas_con_uso"] == 0
        assert registro["entrada_tokens"] is None
        assert registro["salida_tokens"] is None
        assert registro["total_tokens"] is None

    chats = peticiones_chat_stream(fake)
    assert chats[0]["json"]["stream_options"] == {"include_usage": True}


def test_turn_metrics_y_logs_no_contienen_contenido_clave_audio_ni_vectores(
    fake: FakeProvider,
) -> None:
    perfil = str(uuid.uuid4())
    fake.transcriptions.extend([TEXTO_USUARIO_1, TEXTO_USUARIO_2])
    fake.chat_replies.extend(
        [
            ChatReply(
                texto="",
                tool_calls=[
                    {
                        "id": "call_guardar",
                        "name": "recuerdo",
                        "arguments": {"accion": "guardar", "contenido": CONTENIDO_RECUERDO},
                    }
                ],
            ),
            ChatReply(texto=TEXTO_ASISTENTE_1),
            ChatReply(
                texto="",
                tool_calls=[{"id": "call_hora", "name": "hora_fecha", "arguments": {}}],
            ),
            ChatReply(texto=TEXTO_ASISTENTE_2),
        ]
    )

    with (
        cliente_ws(fake) as client,
        client.websocket_connect("/ws/conversation") as ws,
        capturar_eventos_log() as eventos_log,
    ):
        iniciar_sesion(ws, perfil_id=perfil)
        enviar_audio(ws)
        eventos_1 = recibir_hasta(ws, "assistant.done")
        assert eventos_1[-1]["status"] == "completado"
        turno_1 = eventos_1[0]["turno_id"]
        metricas_1 = metricas_del_turno(eventos_log, turno_1)

        esperar(
            lambda: len(client.get("/api/memories", headers={"X-Vox-Profile": perfil}).json()) == 1,
            "Recuerdo guardado en el Perfil",
        )

        enviar_audio(ws)
        eventos_2 = recibir_hasta(ws, "assistant.done")
        assert eventos_2[-1]["status"] == "completado"
        turno_2 = eventos_2[0]["turno_id"]
        metricas_2 = metricas_del_turno(eventos_log, turno_2)

        esperar(
            lambda: len(extracciones(fake)) >= 2,
            "extracciones en segundo plano terminadas",
        )

    assert metricas_1["estado"] == "completado"
    assert metricas_2["estado"] == "completado"
    assert metricas_2["recuerdos_inyectados"] == 1
    assert metricas_2["modo_recuperacion"] == "vectorial"
    assert [h["nombre"] for h in metricas_2["herramientas"]] == ["hora_fecha"]
    assert metricas_2["uso"]["por_operacion"]["embeddings"]["llamadas"] == 1

    chats = peticiones_chat_stream(fake)
    chat_segundo = next(
        peticion
        for peticion in chats
        if any(
            mensaje.get("role") == "user" and mensaje.get("content") == TEXTO_USUARIO_2
            for mensaje in peticion["json"]["messages"]
        )
    )
    prompt_segundo_turno = chat_segundo["json"]["messages"][0]["content"]
    assert CONTENIDO_RECUERDO in prompt_segundo_turno

    vector = FakeProvider._vector_determinista(CONTENIDO_RECUERDO, 1536)
    audio_b64 = base64.b64encode(AUDIO_PRIVADO).decode("ascii")
    serializado_logs = json.dumps(eventos_log, ensure_ascii=False)
    for privado in (
        CLAVE_METRICAS,
        TEXTO_USUARIO_1,
        TEXTO_USUARIO_2,
        TEXTO_ASISTENTE_1,
        TEXTO_ASISTENTE_2,
        CONTENIDO_RECUERDO,
        AUDIO_PRIVADO.decode("ascii"),
        audio_b64,
        json.dumps(vector),
        repr(vector[0]),
        repr(vector[1]),
    ):
        assert privado not in serializado_logs

    lineas_metricas = [evento for evento in eventos_log if evento.get("event") == "turn_metrics"]
    assert len(lineas_metricas) == 2
    for linea in lineas_metricas:
        serializada = json.dumps(linea, ensure_ascii=False)
        assert CLAVE_METRICAS not in serializada
        assert TEXTO_USUARIO_1 not in serializada
        assert TEXTO_USUARIO_2 not in serializada
        assert TEXTO_ASISTENTE_1 not in serializada
        assert TEXTO_ASISTENTE_2 not in serializada
        assert CONTENIDO_RECUERDO not in serializada


async def test_captura_uso_en_respuestas_no_streaming_embeddings_y_stt(
    fake: FakeProvider,
) -> None:
    fake.transcriptions.append("hola")
    fake.extraction_replies.append({"operaciones": []})
    fake.transcription_usage = {"input_tokens": 4, "output_tokens": 2, "total_tokens": 6}
    proveedor = ProveedorResuelto(
        base_url=fake.base_url,
        clave=CLAVE_METRICAS,
        modelos=ModelosProveedor(
            chat="gpt-4o-mini",
            stt="gpt-4o-mini-transcribe",
            tts="gpt-4o-mini-tts",
            embeddings="text-embedding-3-small",
        ),
        voces=VocesProveedor(es="nova", en="alloy"),
        capacidades=CapacidadesProveedor(
            chat=True, stt=True, tts=True, embeddings=True, busqueda_web_nativa=False
        ),
        dimensiones_embeddings=8,
    )
    metricas = MetricasTurno()

    assert await completar_chat(
        proveedor, [{"role": "user", "content": "resume"}], metricas=metricas, operacion="resumen"
    )
    assert await completar_chat_estructurado(
        proveedor,
        [{"role": "user", "content": "extrae"}],
        nombre_esquema="extraccion_recuerdos",
        esquema={"type": "object", "properties": {}},
        metricas=metricas,
        operacion="extraccion",
    )
    await crear_embeddings(proveedor, ["uno", "dos"], metricas=metricas)
    assert (
        await transcribir(
            proveedor, audio=AUDIO_PRIVADO, mime="audio/webm", idioma="es", metricas=metricas
        )
        == "hola"
    )
    await sintetizar(proveedor, texto="Hola.", idioma="es", metricas=metricas)

    uso = metricas.resumen(estado="completado")["uso"]
    assert uso["disponible"] is True
    assert uso["llamadas"] == 5
    assert uso["llamadas_con_uso"] == 4
    assert uso["entrada_tokens"] == 28
    assert uso["salida_tokens"] == 16
    assert uso["total_tokens"] == 44
    assert uso["por_operacion"]["resumen"] == {
        "llamadas": 1,
        "llamadas_con_uso": 1,
        "entrada_tokens": 11,
        "salida_tokens": 7,
        "total_tokens": 18,
    }
    assert uso["por_operacion"]["extraccion"] == {
        "llamadas": 1,
        "llamadas_con_uso": 1,
        "entrada_tokens": 11,
        "salida_tokens": 7,
        "total_tokens": 18,
    }
    assert uso["por_operacion"]["embeddings"] == {
        "llamadas": 1,
        "llamadas_con_uso": 1,
        "entrada_tokens": 2,
        "salida_tokens": None,
        "total_tokens": 2,
    }
    assert uso["por_operacion"]["stt"] == {
        "llamadas": 1,
        "llamadas_con_uso": 1,
        "entrada_tokens": 4,
        "salida_tokens": 2,
        "total_tokens": 6,
    }
    assert uso["por_operacion"]["tts"] == {
        "llamadas": 1,
        "llamadas_con_uso": 0,
        "entrada_tokens": None,
        "salida_tokens": None,
        "total_tokens": None,
    }
