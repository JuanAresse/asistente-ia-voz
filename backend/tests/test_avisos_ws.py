import asyncio
import base64
import json
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import create_engine, create_sessionmaker
from app.main import create_app
from app.models import Perfil
from app.services.avisos import crear_aviso, reclamar_vencidos
from tests.fake_provider import ChatReply, FakeProvider
from tests.helpers import DATABASE_URL, app_client

CLAVE = "sk-avisos-123"


def config_proveedor() -> dict[str, Any]:
    return {
        "preset": "openai",
        "base_url": None,
        "clave": CLAVE,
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


def cabeceras(perfil_id: str) -> dict[str, str]:
    return {"X-Vox-Profile": perfil_id}


@pytest.fixture
def fake() -> Iterator[FakeProvider]:
    proveedor = FakeProvider()
    yield proveedor
    proveedor.close()


@contextmanager
def cliente_ws(fake: FakeProvider) -> Iterator[TestClient]:
    settings = Settings(
        database_url=DATABASE_URL,
        openai_base_url=fake.base_url,
        openai_api_key=None,
        provider_timeout_seconds=3.0,
        avisos_scheduler_interval_seconds=0.05,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        yield client


def iniciar_sesion(ws: Any, *, perfil_id: str, idioma: str = "es") -> None:
    ws.send_json(
        {
            "type": "session.init",
            "perfil_id": perfil_id,
            "idioma": idioma,
            "zona_horaria": "Europe/Madrid",
            "conversacion_id": None,
            "proveedor": config_proveedor(),
        }
    )
    respuesta = ws.receive_json()
    assert respuesta["type"] == "session.ready"


def recibir_hasta(ws: Any, tipo_final: str) -> list[dict[str, Any]]:
    eventos: list[dict[str, Any]] = []
    while True:
        evento: dict[str, Any] = ws.receive_json()
        eventos.append(evento)
        if evento["type"] == tipo_final:
            return eventos


def hacer_turno(
    ws: Any,
    fake: FakeProvider,
    transcripcion: str,
    replies: list[ChatReply],
) -> list[dict[str, Any]]:
    fake.transcriptions.append(transcripcion)
    fake.chat_replies.extend(replies)
    ws.send_json({"type": "utterance", "mime": "audio/webm", "modo": "pulsar_para_hablar"})
    ws.send_bytes(b"audio-falso")
    return recibir_hasta(ws, "assistant.done")


def llamada(
    nombre: str,
    argumentos: dict[str, Any],
    *,
    reply_id: str | None = None,
    texto_final: str = "Hecho.",
) -> list[ChatReply]:
    return [
        ChatReply(
            texto="",
            tool_calls=[
                {
                    "id": reply_id or f"call_{uuid.uuid4().hex[:8]}",
                    "name": nombre,
                    "arguments": argumentos,
                }
            ],
        ),
        ChatReply(texto=texto_final),
    ]


def llamadas(
    tool_calls: list[tuple[str, dict[str, Any]]],
    *,
    texto_final: str = "Hecho.",
) -> list[ChatReply]:
    return [
        ChatReply(
            texto="",
            tool_calls=[
                {
                    "id": f"call_{indice}_{uuid.uuid4().hex[:6]}",
                    "name": nombre,
                    "arguments": argumentos,
                }
                for indice, (nombre, argumentos) in enumerate(tool_calls)
            ],
        ),
        ChatReply(texto=texto_final),
    ]


def resultados_herramienta(fake: FakeProvider) -> list[dict[str, Any]]:
    peticiones = [
        peticion
        for peticion in fake.peticiones("/v1/chat/completions")
        if peticion["json"].get("stream")
    ]
    cuerpo = peticiones[-1]["json"]
    return [
        json.loads(mensaje["content"])
        for mensaje in cuerpo["messages"]
        if mensaje["role"] == "tool"
    ]


def ultimo_resultado(fake: FakeProvider) -> dict[str, Any]:
    return resultados_herramienta(fake)[-1]


def actividad_fin(eventos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        evento
        for evento in eventos
        if evento["type"] == "tool.activity" and evento["phase"] == "end"
    ]


def esperar_aviso(ws: Any, eventos_previos: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    for previo in eventos_previos or []:
        if previo["type"] == "aviso.due":
            return previo
    siguiente: dict[str, Any] = ws.receive_json()
    assert siguiente["type"] == "aviso.due"
    return siguiente


def peticiones_tts(fake: FakeProvider) -> list[dict[str, Any]]:
    return [
        peticion
        for peticion in fake.peticiones("/v1/audio/speech")
        if isinstance(peticion.get("json"), dict)
    ]


def test_temporizador_creates_expires_and_delivers_once_with_tts() -> None:
    proveedor = FakeProvider()
    perfil = str(uuid.uuid4())
    antes = datetime.now(UTC)
    try:
        with cliente_ws(proveedor) as client, client.websocket_connect("/ws/conversation") as ws:
            iniciar_sesion(ws, perfil_id=perfil)
            eventos = hacer_turno(
                ws,
                proveedor,
                "pon un temporizador de un segundo de pasta",
                llamada(
                    "temporizador",
                    {"accion": "crear", "duracion_segundos": 1, "etiqueta": "Pasta"},
                ),
            )
            assert eventos[-1]["status"] == "completado"
            assert actividad_fin(eventos)[0]["ok"] is True
            resultado = ultimo_resultado(proveedor)
            assert resultado["ok"] is True
            datos = resultado["resultado"]
            assert datos["accion"] == "crear"
            aviso = datos["aviso"]
            assert aviso["tipo"] == "temporizador"
            assert aviso["texto"] == "Pasta"
            assert aviso["estado"] == "pendiente"
            due_at = datetime.fromisoformat(aviso["due_at"])
            assert due_at.tzinfo is not None
            assert (
                antes + timedelta(seconds=1) <= due_at <= datetime.now(UTC) + timedelta(seconds=2)
            )

            evento_aviso = esperar_aviso(ws, eventos)
            assert evento_aviso["aviso_id"] == aviso["id"]
            assert evento_aviso["tipo"] == "temporizador"
            assert evento_aviso["texto"] == "Pasta"
            assert evento_aviso["estado"] == "entregado"
            assert evento_aviso["entregado_en"] is not None
            assert evento_aviso["mime"] == "audio/wav"
            audio = base64.b64decode(str(evento_aviso["audio_b64"]))
            assert audio.startswith(b"RIFF")

            tts = peticiones_tts(proveedor)
            peticion_aviso = next(
                peticion for peticion in tts if peticion["json"]["input"] == "Temporizador: Pasta"
            )
            assert peticion_aviso["json"]["voice"] == "nova"
            assert peticion_aviso["headers"]["authorization"] == f"Bearer {CLAVE}"

            despues = client.get("/api/avisos", headers=cabeceras(perfil))
            assert despues.status_code == 200
            assert [item["id"] for item in despues.json()] == [aviso["id"]]
            assert despues.json()[0]["estado"] == "entregado"
            assert despues.json()[0]["entregado_en"] is not None

            cancelar_entregado = client.delete(
                f"/api/avisos/{aviso['id']}", headers=cabeceras(perfil)
            )
            assert cancelar_entregado.status_code == 409
            assert cancelar_entregado.json()["error"]["code"] == "aviso_no_pendiente"

        # Al reconectar no se vuelve a entregar el mismo Aviso.
        time.sleep(0.15)
        with cliente_ws(proveedor) as client, client.websocket_connect("/ws/conversation") as ws:
            iniciar_sesion(ws, perfil_id=perfil)
            ws.send_json({"type": "ping"})
            assert ws.receive_json()["type"] == "pong"
    finally:
        proveedor.close()


def test_english_aviso_announcement_uses_english_text_and_voice() -> None:
    proveedor = FakeProvider()
    perfil = str(uuid.uuid4())
    due_at = (datetime.now(UTC) + timedelta(seconds=2)).isoformat()
    try:
        with cliente_ws(proveedor) as client, client.websocket_connect("/ws/conversation") as ws:
            iniciar_sesion(ws, perfil_id=perfil, idioma="en")
            creado = client.post(
                "/api/avisos",
                headers=cabeceras(perfil),
                json={"tipo": "recordatorio", "texto": "Call the dentist", "due_at": due_at},
            )
            assert creado.status_code == 201
            evento_aviso = ws.receive_json()
            assert evento_aviso["type"] == "aviso.due"
            assert evento_aviso["texto"] == "Call the dentist"
            assert "audio_b64" in evento_aviso

        peticion = next(
            peticion
            for peticion in peticiones_tts(proveedor)
            if peticion["json"]["input"] == "Reminder: Call the dentist"
        )
        assert peticion["json"]["voice"] == "alloy"
    finally:
        proveedor.close()


def test_recordatorio_pending_while_offline_is_delivered_on_reconnect_with_local_time() -> None:
    proveedor = FakeProvider()
    perfil = str(uuid.uuid4())
    objetivo = (datetime.now(UTC) + timedelta(seconds=10)).replace(microsecond=0)
    fecha_local = objetivo.astimezone(ZoneInfo("Europe/Madrid")).strftime("%Y-%m-%dT%H:%M:%S")
    try:
        with cliente_ws(proveedor) as client:
            with client.websocket_connect("/ws/conversation") as ws:
                iniciar_sesion(ws, perfil_id=perfil)
                eventos = hacer_turno(
                    ws,
                    proveedor,
                    "recuérdame llamar al dentista",
                    llamada(
                        "recordatorio",
                        {
                            "accion": "crear",
                            "texto": "Llamar al dentista",
                            "fecha_hora": fecha_local,
                        },
                    ),
                )
                assert eventos[-1]["status"] == "completado"
                resultado = ultimo_resultado(proveedor)
                assert resultado["ok"] is True
                aviso = resultado["resultado"]["aviso"]
                assert aviso["tipo"] == "recordatorio"
                assert aviso["texto"] == "Llamar al dentista"
                assert datetime.fromisoformat(aviso["due_at"]) == objetivo
                aviso_id = aviso["id"]
                assert not [evento for evento in eventos if evento["type"] == "aviso.due"]

            restante = (objetivo - datetime.now(UTC)).total_seconds()
            if restante > 0:
                time.sleep(restante + 0.25)
            time.sleep(0.15)
            pendiente = client.get("/api/avisos", headers=cabeceras(perfil)).json()
            assert len(pendiente) == 1
            assert pendiente[0]["id"] == aviso_id
            assert pendiente[0]["estado"] == "pendiente"
            assert pendiente[0]["entregado_en"] is None

            with client.websocket_connect("/ws/conversation") as ws:
                iniciar_sesion(ws, perfil_id=perfil)
                evento_aviso = ws.receive_json()
                assert evento_aviso["type"] == "aviso.due"
                assert evento_aviso["aviso_id"] == aviso_id
                assert evento_aviso["tipo"] == "recordatorio"
                assert evento_aviso["texto"] == "Llamar al dentista"
                assert evento_aviso["estado"] == "entregado"
                assert "audio_b64" in evento_aviso

            entregado = client.get("/api/avisos", headers=cabeceras(perfil)).json()
            assert entregado[0]["estado"] == "entregado"
            assert entregado[0]["entregado_en"] is not None

        anuncios = [peticion["json"]["input"] for peticion in peticiones_tts(proveedor)]
        assert "Recordatorio: Llamar al dentista" in anuncios
    finally:
        proveedor.close()


def test_recordatorio_rejects_past_date_and_tools_list_and_cancel_without_breaking_turns() -> None:
    proveedor = FakeProvider()
    perfil = str(uuid.uuid4())
    try:
        with cliente_ws(proveedor) as client, client.websocket_connect("/ws/conversation") as ws:
            iniciar_sesion(ws, perfil_id=perfil)

            eventos = hacer_turno(
                ws,
                proveedor,
                "prueba de errores de avisos",
                llamadas(
                    [
                        (
                            "recordatorio",
                            {
                                "accion": "crear",
                                "texto": "Llamar al dentista",
                                "fecha_hora": "2020-01-01T09:00",
                            },
                        ),
                        (
                            "recordatorio",
                            {
                                "accion": "crear",
                                "texto": "Llamar",
                                "fecha_hora": "mañana por la tarde",
                            },
                        ),
                        ("recordatorio", {"accion": "listar"}),
                        ("temporizador", {"accion": "listar"}),
                        (
                            "recordatorio",
                            {"accion": "cancelar", "aviso_id": str(uuid.uuid4())},
                        ),
                        (
                            "temporizador",
                            {
                                "accion": "crear",
                                "duracion_segundos": 600,
                                "etiqueta": "Té",
                            },
                        ),
                    ],
                    texto_final="Lo siento, esa fecha ya pasó.",
                ),
            )
            assert eventos[-1]["status"] == "completado"
            assert eventos[-1]["text"] == "Lo siento, esa fecha ya pasó."
            resultados = resultados_herramienta(proveedor)
            assert len(resultados) == 6
            assert resultados[0]["ok"] is False
            assert resultados[0]["error"]["code"] == "fecha_pasada"
            assert "ya ha pasado" in resultados[0]["error"]["message"]
            assert resultados[1]["error"]["code"] == "fecha_invalida"
            assert resultados[2]["ok"] is True
            assert resultados[2]["resultado"]["total"] == 0
            assert resultados[3]["ok"] is True
            assert resultados[3]["resultado"]["total"] == 0
            assert resultados[4]["error"]["code"] == "aviso_no_encontrado"
            assert resultados[5]["ok"] is True
            timer_id = resultados[5]["resultado"]["aviso"]["id"]
            assert resultados[5]["resultado"]["aviso"]["estado"] == "pendiente"
            assert [fin["ok"] for fin in actividad_fin(eventos)] == [
                False,
                False,
                True,
                True,
                False,
                True,
            ]

            hacer_turno(
                ws,
                proveedor,
                "recuérdame llamar al dentista",
                llamada(
                    "recordatorio",
                    {"accion": "crear", "texto": "Llamar al dentista", "en_dias": 1},
                ),
            )
            creado = ultimo_resultado(proveedor)
            assert creado["ok"] is True
            aviso_id = creado["resultado"]["aviso"]["id"]
            assert creado["resultado"]["aviso"]["due_at"] is not None

            hacer_turno(
                ws,
                proveedor,
                "gestiona mis avisos",
                llamadas(
                    [
                        ("recordatorio", {"accion": "listar"}),
                        ("temporizador", {"accion": "listar"}),
                        ("recordatorio", {"accion": "cancelar", "aviso_id": aviso_id}),
                        ("temporizador", {"accion": "cancelar", "aviso_id": timer_id}),
                        ("recordatorio", {"accion": "listar"}),
                        ("temporizador", {"accion": "listar"}),
                        ("recordatorio", {"accion": "cancelar", "aviso_id": aviso_id}),
                    ],
                    texto_final="Avisos cancelados.",
                ),
            )
            gestion = resultados_herramienta(proveedor)
            assert len(gestion) == 7
            assert gestion[0]["resultado"]["total"] == 1
            assert gestion[0]["resultado"]["avisos"][0]["id"] == aviso_id
            assert gestion[1]["resultado"]["total"] == 1
            assert gestion[1]["resultado"]["avisos"][0]["id"] == timer_id
            assert gestion[2]["ok"] is True
            assert gestion[2]["resultado"]["estado"] == "cancelado"
            assert gestion[2]["resultado"]["aviso"]["estado"] == "cancelado"
            assert gestion[3]["ok"] is True
            assert gestion[3]["resultado"]["estado"] == "cancelado"
            assert gestion[4]["resultado"]["total"] == 0
            assert gestion[5]["resultado"]["total"] == 0
            assert gestion[6]["error"]["code"] == "aviso_no_pendiente"

            todos = client.get("/api/avisos", headers=cabeceras(perfil)).json()
            assert len(todos) == 2
            assert {item["estado"] for item in todos} == {"cancelado"}
    finally:
        proveedor.close()


def test_aviso_is_delivered_without_audio_when_tts_fails() -> None:
    proveedor = FakeProvider()
    perfil = str(uuid.uuid4())
    due_at = (datetime.now(UTC) + timedelta(seconds=2)).isoformat()
    try:
        with cliente_ws(proveedor) as client, client.websocket_connect("/ws/conversation") as ws:
            iniciar_sesion(ws, perfil_id=perfil)
            creado = client.post(
                "/api/avisos",
                headers=cabeceras(perfil),
                json={"tipo": "temporizador", "texto": "Hervir", "due_at": due_at},
            )
            assert creado.status_code == 201
            aviso_id = creado.json()["id"]
            proveedor.mode = "500"
            evento_aviso = ws.receive_json()
            assert evento_aviso["type"] == "aviso.due"
            assert evento_aviso["aviso_id"] == aviso_id
            assert evento_aviso["tipo"] == "temporizador"
            assert evento_aviso["texto"] == "Hervir"
            assert evento_aviso["estado"] == "entregado"
            assert "audio_b64" not in evento_aviso
            assert "mime" not in evento_aviso

            entregado = client.get("/api/avisos", headers=cabeceras(perfil)).json()
            assert entregado[0]["estado"] == "entregado"
    finally:
        proveedor.close()


async def test_reclamar_vencidos_is_atomic_under_concurrency() -> None:
    engine = create_engine(DATABASE_URL)
    sessionmaker = create_sessionmaker(engine)
    perfil_id = uuid.uuid4()
    ahora = datetime.now(UTC)
    try:
        async with sessionmaker() as session:
            session.add(Perfil(id=perfil_id))
            await session.commit()
            aviso = await crear_aviso(
                session,
                perfil_id,
                tipo="temporizador",
                texto="Concurrente",
                due_at=ahora - timedelta(seconds=1),
            )
            aviso_id = aviso.id

        async def reclamar() -> list[uuid.UUID]:
            async with sessionmaker() as session:
                avisos = await reclamar_vencidos(session, perfiles=[perfil_id], ahora=ahora)
                return [item.id for item in avisos]

        resultados = await asyncio.gather(*(reclamar() for _ in range(5)))
        reclamados = [aviso_id for lote in resultados for aviso_id in lote]
        assert reclamados == [aviso_id]
    finally:
        await engine.dispose()


async def test_avisos_rest_crud_validation_isolation_export_and_delete_memory() -> None:
    perfil_a = str(uuid.uuid4())
    perfil_b = str(uuid.uuid4())
    a = cabeceras(perfil_a)
    b = cabeceras(perfil_b)
    futuro = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    async with app_client(DATABASE_URL) as client:
        sin_cabecera = await client.get("/api/avisos")
        assert sin_cabecera.status_code == 400
        assert sin_cabecera.json()["error"]["code"] == "perfil_requerido"

        creado_a = await client.post(
            "/api/avisos",
            headers=a,
            json={
                "tipo": "recordatorio",
                "texto": "  Llamar al dentista  ",
                "due_at": futuro,
            },
        )
        assert creado_a.status_code == 201
        aviso_a = creado_a.json()
        assert aviso_a["perfil_id"] == perfil_a
        assert aviso_a["tipo"] == "recordatorio"
        assert aviso_a["texto"] == "Llamar al dentista"
        assert aviso_a["estado"] == "pendiente"
        assert aviso_a["entregado_en"] is None
        assert datetime.fromisoformat(aviso_a["due_at"]).tzinfo is not None
        assert "creado_en" in aviso_a

        creado_b = await client.post(
            "/api/avisos",
            headers=b,
            json={"tipo": "temporizador", "texto": "Pasta", "due_at": futuro},
        )
        assert creado_b.status_code == 201
        aviso_b = creado_b.json()
        assert aviso_b["perfil_id"] == perfil_b

        listado_a = await client.get("/api/avisos", headers=a)
        assert listado_a.status_code == 200
        assert [item["id"] for item in listado_a.json()] == [aviso_a["id"]]
        assert [item["id"] for item in (await client.get("/api/avisos", headers=b)).json()] == [
            aviso_b["id"]
        ]
        assert (await client.get("/api/avisos?tipo=recordatorio", headers=a)).json()[0][
            "id"
        ] == aviso_a["id"]
        assert (await client.get("/api/avisos?tipo=temporizador", headers=a)).json() == []
        assert (await client.get("/api/avisos?estado=entregado", headers=a)).json() == []

        for cuerpo, esperado_status, esperado_code in (
            (
                {"tipo": "recordatorio", "texto": "Pasado", "due_at": "2020-01-01T09:00:00+00:00"},
                400,
                "fecha_pasada",
            ),
            (
                {"tipo": "recordatorio", "texto": "Sin zona", "due_at": "2099-01-01T09:00:00"},
                422,
                "peticion_invalida",
            ),
            (
                {"tipo": "recordatorio", "texto": "   ", "due_at": futuro},
                422,
                "peticion_invalida",
            ),
            (
                {"tipo": "otro", "texto": "Tipo", "due_at": futuro},
                422,
                "peticion_invalida",
            ),
            (
                {"tipo": "recordatorio", "texto": "Extra", "due_at": futuro, "extra": 1},
                422,
                "peticion_invalida",
            ),
            (
                {"tipo": "recordatorio", "texto": "Fecha mala", "due_at": "no-es-fecha"},
                422,
                "peticion_invalida",
            ),
        ):
            invalida = await client.post("/api/avisos", headers=a, json=cuerpo)
            assert invalida.status_code == esperado_status
            assert invalida.json()["error"]["code"] == esperado_code

        ajeno = await client.delete(f"/api/avisos/{aviso_a['id']}", headers=b)
        assert ajeno.status_code == 404
        assert ajeno.json()["error"]["code"] == "aviso_no_encontrado"

        cancelado = await client.delete(f"/api/avisos/{aviso_a['id']}", headers=a)
        assert cancelado.status_code == 200
        assert cancelado.json()["estado"] == "cancelado"
        cancelado_repetido = await client.delete(f"/api/avisos/{aviso_a['id']}", headers=a)
        assert cancelado_repetido.status_code == 409
        assert cancelado_repetido.json()["error"]["code"] == "aviso_no_pendiente"

        export_a = await client.get("/api/profile/export", headers=a)
        assert export_a.status_code == 200
        cuerpo_a = export_a.json()
        assert [aviso["id"] for aviso in cuerpo_a["avisos"]] == [aviso_a["id"]]
        assert cuerpo_a["avisos"][0]["estado"] == "cancelado"
        assert cuerpo_a["avisos"][0]["texto"] == "Llamar al dentista"
        export_b = (await client.get("/api/profile/export", headers=b)).json()
        assert [aviso["id"] for aviso in export_b["avisos"]] == [aviso_b["id"]]

        borrar_a = await client.delete("/api/profile/memory", headers=a)
        assert borrar_a.status_code == 204
        assert (await client.get("/api/avisos", headers=a)).json() == []
        assert (await client.get("/api/profile/export", headers=a)).json()["avisos"] == []
        assert (await client.get("/api/profile", headers=a)).status_code == 200
        assert [(aviso["id"], aviso["estado"]) for aviso in export_b["avisos"]] == [
            (aviso_b["id"], "pendiente")
        ]
        export_b_despues = (await client.get("/api/profile/export", headers=b)).json()
        assert [aviso["id"] for aviso in export_b_despues["avisos"]] == [aviso_b["id"]]
