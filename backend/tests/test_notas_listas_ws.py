import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.fake_provider import ChatReply, FakeProvider
from tests.helpers import DATABASE_URL, app_client

CLAVE = "sk-notas-listas-123"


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
    )
    app = create_app(settings)
    with TestClient(app) as client:
        yield client


def iniciar_sesion(ws: Any, *, perfil_id: str) -> None:
    ws.send_json(
        {
            "type": "session.init",
            "perfil_id": perfil_id,
            "idioma": "es",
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


def llamada(accion: str, **argumentos: Any) -> list[ChatReply]:
    if accion.startswith("notas_"):
        nombre = "notas"
        accion_limpia = accion.removeprefix("notas_")
    else:
        nombre = "listas"
        accion_limpia = accion.removeprefix("listas_")
    tool_call: dict[str, Any] = {
        "id": f"call_{accion}_{uuid.uuid4().hex[:6]}",
        "name": nombre,
        "arguments": {"accion": accion_limpia, **argumentos},
    }
    return [
        ChatReply(texto="", tool_calls=[tool_call]),
        ChatReply(texto="Hecho."),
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


def test_notas_tool_creates_lists_searches_and_deletes_per_profile(fake: FakeProvider) -> None:
    perfil_a = str(uuid.uuid4())
    perfil_b = str(uuid.uuid4())
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        nota_b = client.post(
            "/api/notes",
            headers=cabeceras(perfil_b),
            json={"contenido": "Nota privada de B"},
        )
        assert nota_b.status_code == 201
        iniciar_sesion(ws, perfil_id=perfil_a)

        eventos = hacer_turno(
            ws,
            fake,
            "apunta que la wifi es casa-123",
            llamada("notas_crear", contenido="La wifi es casa-123"),
        )
        assert eventos[-1]["status"] == "completado"
        assert actividad_fin(eventos)[0]["ok"] is True
        creada = ultimo_resultado(fake)
        assert creada["ok"] is True
        assert creada["resultado"]["accion"] == "crear"
        nota = creada["resultado"]["nota"]
        assert nota["contenido"] == "La wifi es casa-123"

        listado = client.get("/api/notes", headers=cabeceras(perfil_a))
        assert listado.status_code == 200
        assert [item["id"] for item in listado.json()] == [nota["id"]]
        assert [
            item["contenido"]
            for item in client.get("/api/notes", headers=cabeceras(perfil_b)).json()
        ] == ["Nota privada de B"]

        hacer_turno(
            ws,
            fake,
            "léeme mis notas",
            llamada("notas_listar"),
        )
        resultado_listar = ultimo_resultado(fake)
        assert resultado_listar["ok"] is True
        assert resultado_listar["resultado"]["accion"] == "listar"
        assert resultado_listar["resultado"]["total"] == 1
        assert resultado_listar["resultado"]["notas"][0]["contenido"] == "La wifi es casa-123"

        hacer_turno(
            ws,
            fake,
            "busca la nota de la wifi",
            llamada("notas_buscar", consulta="WIFI"),
        )
        resultado_buscar = ultimo_resultado(fake)
        assert resultado_buscar["ok"] is True
        assert resultado_buscar["resultado"]["accion"] == "buscar"
        assert resultado_buscar["resultado"]["total"] == 1
        assert resultado_buscar["resultado"]["notas"][0]["id"] == nota["id"]

        hacer_turno(
            ws,
            fake,
            "borra la nota de la wifi",
            llamada("notas_borrar", nota_id=nota["id"]),
        )
        resultado_borrar = ultimo_resultado(fake)
        assert resultado_borrar["ok"] is True
        assert resultado_borrar["resultado"]["estado"] == "borrada"
        assert client.get("/api/notes", headers=cabeceras(perfil_a)).json() == []
        assert [
            item["contenido"]
            for item in client.get("/api/notes", headers=cabeceras(perfil_b)).json()
        ] == ["Nota privada de B"]


def test_notas_and_listas_tool_errors_do_not_break_turns(fake: FakeProvider) -> None:
    perfil = str(uuid.uuid4())
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil)

        eventos = hacer_turno(
            ws,
            fake,
            "borra una nota inexistente",
            llamada("notas_borrar", contenido="no existe"),
        )
        assert eventos[-1]["status"] == "completado"
        assert actividad_fin(eventos)[0]["ok"] is False
        resultado = ultimo_resultado(fake)
        assert resultado == {
            "ok": False,
            "error": {
                "code": "nota_no_encontrada",
                "message": "No se encontró esa Nota en el Perfil",
            },
        }

        eventos = hacer_turno(
            ws,
            fake,
            "añade leche a una lista que no existe",
            llamada("listas_anadir", nombre="Lista inexistente", texto="leche"),
        )
        assert eventos[-1]["status"] == "completado"
        assert actividad_fin(eventos)[0]["ok"] is False
        assert ultimo_resultado(fake)["error"]["code"] == "lista_no_encontrada"

        eventos = hacer_turno(
            ws,
            fake,
            "lista nota con argumentos inválidos",
            [
                ChatReply(
                    texto="",
                    tool_calls=[
                        {
                            "id": "call_invalida",
                            "name": "notas",
                            "arguments": {"accion": "crear"},
                        }
                    ],
                ),
                ChatReply(texto="Lo siento."),
            ],
        )
        assert eventos[-1]["status"] == "completado"
        assert actividad_fin(eventos)[0]["ok"] is False
        assert ultimo_resultado(fake)["error"]["code"] == "argumentos_invalidos"

        conversaciones = client.get("/api/conversations", headers=cabeceras(perfil)).json()
        detalle = client.get(
            f"/api/conversations/{conversaciones[0]['id']}", headers=cabeceras(perfil)
        ).json()
        assert [turno["estado"] for turno in detalle["turnos"]] == [
            "completado",
            "completado",
            "completado",
        ]
        assert detalle["turnos"][0]["herramientas"][0]["ok"] is False


def test_listas_tool_crud_duplicates_and_missing_errors(fake: FakeProvider) -> None:
    perfil_a = str(uuid.uuid4())
    perfil_b = str(uuid.uuid4())
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        lista_b = client.post(
            "/api/lists",
            headers=cabeceras(perfil_b),
            json={"nombre": "Lista de la compra"},
        )
        assert lista_b.status_code == 201
        item_b = client.post(
            f"/api/lists/{lista_b.json()['id']}/items",
            headers=cabeceras(perfil_b),
            json={"texto": "huevos"},
        )
        assert item_b.status_code == 201
        iniciar_sesion(ws, perfil_id=perfil_a)

        hacer_turno(
            ws,
            fake,
            "crea la lista de la compra",
            llamada("listas_crear", nombre="Lista de la compra"),
        )
        creada = ultimo_resultado(fake)
        assert creada["ok"] is True
        lista_id = creada["resultado"]["lista"]["id"]
        assert creada["resultado"]["lista"]["nombre"] == "Lista de la compra"

        hacer_turno(
            ws,
            fake,
            "crea otra lista de la compra",
            llamada("listas_crear", nombre="LISTA DE LA COMPRA"),
        )
        duplicada = ultimo_resultado(fake)
        assert duplicada["ok"] is False
        assert duplicada["error"]["code"] == "lista_duplicada"

        hacer_turno(
            ws,
            fake,
            "añade leche a la lista de la compra",
            llamada("listas_anadir", nombre="lista de la compra", texto="leche"),
        )
        anadida = ultimo_resultado(fake)
        assert anadida["ok"] is True
        assert anadida["resultado"]["elemento"]["texto"] == "leche"
        assert anadida["resultado"]["elemento"]["hecho"] is False
        assert anadida["resultado"]["elemento"]["posicion"] == 1

        hacer_turno(
            ws,
            fake,
            "añade pan",
            llamada("listas_anadir", lista_id=lista_id, texto="pan"),
        )
        pan = ultimo_resultado(fake)["resultado"]["elemento"]
        assert pan["posicion"] == 2
        pan_id = pan["id"]

        hacer_turno(ws, fake, "léeme las listas", llamada("listas_listar"))
        listas = ultimo_resultado(fake)["resultado"]
        assert listas["total"] == 1
        assert listas["listas"][0]["id"] == lista_id
        assert [elemento["texto"] for elemento in listas["listas"][0]["elementos"]] == [
            "leche",
            "pan",
        ]

        hacer_turno(
            ws,
            fake,
            "léeme la lista de la compra",
            llamada("listas_listar_elementos", nombre="lista de la compra"),
        )
        elementos = ultimo_resultado(fake)["resultado"]
        assert elementos["total"] == 2
        assert [elemento["texto"] for elemento in elementos["elementos"]] == ["leche", "pan"]

        hacer_turno(
            ws,
            fake,
            "marca pan",
            llamada("listas_marcar", nombre="lista de la compra", texto="pan"),
        )
        marcado = ultimo_resultado(fake)["resultado"]
        assert marcado["estado"] == "marcado"
        assert marcado["elemento"]["hecho"] is True

        hacer_turno(
            ws,
            fake,
            "desmarca pan",
            llamada("listas_desmarcar", nombre="lista de la compra", item_id=pan_id),
        )
        desmarcado = ultimo_resultado(fake)["resultado"]
        assert desmarcado["estado"] == "desmarcado"
        assert desmarcado["elemento"]["hecho"] is False

        hacer_turno(
            ws,
            fake,
            "quita leche",
            llamada("listas_quitar", nombre="lista de la compra", texto="leche"),
        )
        assert ultimo_resultado(fake)["resultado"]["estado"] == "quitado"

        hacer_turno(
            ws,
            fake,
            "quita leche otra vez",
            llamada("listas_quitar", nombre="lista de la compra", texto="leche"),
        )
        assert ultimo_resultado(fake)["error"]["code"] == "elemento_no_encontrado"

        hacer_turno(
            ws,
            fake,
            "marca una lista inexistente",
            llamada("listas_marcar", nombre="Otra lista", texto="pan"),
        )
        assert ultimo_resultado(fake)["error"]["code"] == "lista_no_encontrada"

        hacer_turno(
            ws,
            fake,
            "léeme una lista inexistente",
            llamada("listas_listar_elementos", nombre="Otra lista"),
        )
        assert ultimo_resultado(fake)["error"]["code"] == "lista_no_encontrada"

        hacer_turno(
            ws,
            fake,
            "borra una lista inexistente",
            llamada("listas_borrar", nombre="Otra lista"),
        )
        assert ultimo_resultado(fake)["error"]["code"] == "lista_no_encontrada"

        listas_a = client.get("/api/lists", headers=cabeceras(perfil_a)).json()
        assert len(listas_a) == 1
        assert [elemento["texto"] for elemento in listas_a[0]["elementos"]] == ["pan"]

        hacer_turno(
            ws,
            fake,
            "borra la lista de la compra",
            llamada("listas_borrar", nombre="lista de la compra"),
        )
        assert ultimo_resultado(fake)["resultado"]["estado"] == "borrada"
        assert client.get("/api/lists", headers=cabeceras(perfil_a)).json() == []

        listas_b = client.get("/api/lists", headers=cabeceras(perfil_b)).json()
        assert len(listas_b) == 1
        assert listas_b[0]["nombre"] == "Lista de la compra"
        assert [elemento["texto"] for elemento in listas_b[0]["elementos"]] == ["huevos"]


async def test_notes_rest_crud_validation_and_isolation() -> None:
    perfil_a = str(uuid.uuid4())
    perfil_b = str(uuid.uuid4())
    a = cabeceras(perfil_a)
    b = cabeceras(perfil_b)
    async with app_client(DATABASE_URL) as client:
        sin_cabecera = await client.get("/api/notes")
        assert sin_cabecera.status_code == 400
        assert sin_cabecera.json()["error"]["code"] == "perfil_requerido"

        creada = await client.post(
            "/api/notes", headers=a, json={"contenido": "  La wifi es casa-123  "}
        )
        assert creada.status_code == 201
        nota = creada.json()
        assert nota["perfil_id"] == perfil_a
        assert nota["contenido"] == "La wifi es casa-123"
        assert "creado_en" in nota
        assert "actualizado_en" in nota

        listado_a = await client.get("/api/notes", headers=a)
        assert [item["id"] for item in listado_a.json()] == [nota["id"]]
        assert (await client.get("/api/notes", headers=b)).json() == []

        assert (await client.get(f"/api/notes/{nota['id']}", headers=a)).status_code == 200
        ajena = await client.get(f"/api/notes/{nota['id']}", headers=b)
        assert ajena.status_code == 404
        assert ajena.json()["error"]["code"] == "nota_no_encontrada"
        patch_ajeno = await client.patch(
            f"/api/notes/{nota['id']}", headers=b, json={"contenido": "Intrusión"}
        )
        assert patch_ajeno.status_code == 404
        assert patch_ajeno.json()["error"]["code"] == "nota_no_encontrada"
        delete_ajeno = await client.delete(f"/api/notes/{nota['id']}", headers=b)
        assert delete_ajeno.status_code == 404
        assert delete_ajeno.json()["error"]["code"] == "nota_no_encontrada"

        actualizada = await client.patch(
            f"/api/notes/{nota['id']}", headers=a, json={"contenido": "La wifi es casa-456"}
        )
        assert actualizada.status_code == 200
        assert actualizada.json()["contenido"] == "La wifi es casa-456"

        for cuerpo in ({"contenido": "   "}, {"contenido": ""}, {"contenido": "x", "extra": 1}):
            invalida = await client.post("/api/notes", headers=a, json=cuerpo)
            assert invalida.status_code == 422
            assert invalida.json()["error"]["code"] == "peticion_invalida"

        borrada = await client.delete(f"/api/notes/{nota['id']}", headers=a)
        assert borrada.status_code == 204
        desaparecida = await client.get(f"/api/notes/{nota['id']}", headers=a)
        assert desaparecida.status_code == 404
        assert desaparecida.json()["error"]["code"] == "nota_no_encontrada"
        assert (await client.get("/api/notes", headers=a)).json() == []


async def test_lists_rest_crud_items_validation_and_isolation() -> None:
    perfil_a = str(uuid.uuid4())
    perfil_b = str(uuid.uuid4())
    a = cabeceras(perfil_a)
    b = cabeceras(perfil_b)
    async with app_client(DATABASE_URL) as client:
        lista_a = await client.post("/api/lists", headers=a, json={"nombre": "Lista de la compra"})
        assert lista_a.status_code == 201
        cuerpo_a = lista_a.json()
        assert cuerpo_a["perfil_id"] == perfil_a
        assert cuerpo_a["nombre"] == "Lista de la compra"
        assert cuerpo_a["elementos"] == []

        duplicada = await client.post(
            "/api/lists", headers=a, json={"nombre": "LISTA DE LA COMPRA"}
        )
        assert duplicada.status_code == 409
        assert duplicada.json()["error"]["code"] == "lista_duplicada"

        lista_b = await client.post("/api/lists", headers=b, json={"nombre": "Lista de la compra"})
        assert lista_b.status_code == 201
        assert lista_b.json()["perfil_id"] == perfil_b

        segunda = await client.post("/api/lists", headers=a, json={"nombre": "Tareas"})
        assert segunda.status_code == 201
        segunda_id = segunda.json()["id"]

        renombrada = await client.patch(
            f"/api/lists/{segunda_id}", headers=a, json={"nombre": "Pendientes"}
        )
        assert renombrada.status_code == 200
        assert renombrada.json()["nombre"] == "Pendientes"
        renombrada_mayus = await client.patch(
            f"/api/lists/{segunda_id}", headers=a, json={"nombre": "PENDIENTES"}
        )
        assert renombrada_mayus.status_code == 200
        assert renombrada_mayus.json()["nombre"] == "PENDIENTES"
        choque = await client.patch(
            f"/api/lists/{segunda_id}", headers=a, json={"nombre": "lista de la compra"}
        )
        assert choque.status_code == 409
        assert choque.json()["error"]["code"] == "lista_duplicada"

        listas_a = (await client.get("/api/lists", headers=a)).json()
        assert {item["nombre"] for item in listas_a} == {"Lista de la compra", "PENDIENTES"}
        listas_b = (await client.get("/api/lists", headers=b)).json()
        assert [item["id"] for item in listas_b] == [lista_b.json()["id"]]

        lista_id = cuerpo_a["id"]
        for cabecera, codigo in ((b, "lista_no_encontrada"), (a, "lista_no_encontrada")):
            ruta = f"/api/lists/{lista_id if cabecera is b else lista_b.json()['id']}"
            ajena = await client.patch(ruta, headers=cabecera, json={"nombre": "Robada"})
            assert ajena.status_code == 404
            assert ajena.json()["error"]["code"] == codigo
            borrada_ajena = await client.delete(ruta, headers=cabecera)
            assert borrada_ajena.status_code == 404
            assert borrada_ajena.json()["error"]["code"] == codigo

        primero = await client.post(
            f"/api/lists/{lista_id}/items", headers=a, json={"texto": "  leche  "}
        )
        assert primero.status_code == 201
        item_1 = primero.json()
        assert item_1["texto"] == "leche"
        assert item_1["hecho"] is False
        assert item_1["posicion"] == 1
        segundo = await client.post(
            f"/api/lists/{lista_id}/items", headers=a, json={"texto": "pan"}
        )
        assert segundo.status_code == 201
        item_2 = segundo.json()
        assert item_2["posicion"] == 2

        invalido = await client.post(
            f"/api/lists/{lista_id}/items", headers=a, json={"texto": "   "}
        )
        assert invalido.status_code == 422
        assert invalido.json()["error"]["code"] == "peticion_invalida"

        detalle = await client.get(f"/api/lists/{lista_id}", headers=a)
        assert [elemento["id"] for elemento in detalle.json()["elementos"]] == [
            item_1["id"],
            item_2["id"],
        ]

        marcado = await client.patch(
            f"/api/lists/{lista_id}/items/{item_2['id']}", headers=a, json={"hecho": True}
        )
        assert marcado.status_code == 200
        assert marcado.json()["hecho"] is True
        editado = await client.patch(
            f"/api/lists/{lista_id}/items/{item_2['id']}",
            headers=a,
            json={"texto": "pan integral", "hecho": False},
        )
        assert editado.status_code == 200
        assert editado.json()["texto"] == "pan integral"
        assert editado.json()["hecho"] is False
        vacio = await client.patch(
            f"/api/lists/{lista_id}/items/{item_2['id']}", headers=a, json={}
        )
        assert vacio.status_code == 422
        assert vacio.json()["error"]["code"] == "peticion_invalida"

        item_ajeno = await client.patch(
            f"/api/lists/{lista_id}/items/{item_2['id']}", headers=b, json={"hecho": True}
        )
        assert item_ajeno.status_code == 404
        assert item_ajeno.json()["error"]["code"] == "lista_no_encontrada"
        item_inexistente = await client.patch(
            f"/api/lists/{lista_id}/items/{uuid.uuid4()}", headers=a, json={"hecho": True}
        )
        assert item_inexistente.status_code == 404
        assert item_inexistente.json()["error"]["code"] == "elemento_no_encontrado"

        assert (
            await client.get(f"/api/lists/{lista_id}/items/{item_1['id']}", headers=a)
        ).status_code == 200
        assert (
            await client.get(f"/api/lists/{lista_id}/items/{item_1['id']}", headers=b)
        ).status_code == 404

        item_b = await client.post(
            f"/api/lists/{lista_b.json()['id']}/items",
            headers=b,
            json={"texto": "huevos"},
        )
        assert item_b.status_code == 201

        borrado_item = await client.delete(f"/api/lists/{lista_id}/items/{item_1['id']}", headers=a)
        assert borrado_item.status_code == 204
        borrado_repetido = await client.delete(
            f"/api/lists/{lista_id}/items/{item_1['id']}", headers=a
        )
        assert borrado_repetido.status_code == 404
        assert borrado_repetido.json()["error"]["code"] == "elemento_no_encontrado"

        borrada = await client.delete(f"/api/lists/{lista_id}", headers=a)
        assert borrada.status_code == 204
        no_existe = await client.get(f"/api/lists/{lista_id}", headers=a)
        assert no_existe.status_code == 404
        assert no_existe.json()["error"]["code"] == "lista_no_encontrada"

        listas_b = (await client.get("/api/lists", headers=b)).json()
        assert len(listas_b) == 1
        assert [elemento["texto"] for elemento in listas_b[0]["elementos"]] == ["huevos"]


async def test_export_and_delete_memory_include_notes_lists_and_items_per_profile() -> None:
    perfil_a = str(uuid.uuid4())
    perfil_b = str(uuid.uuid4())
    a = cabeceras(perfil_a)
    b = cabeceras(perfil_b)
    async with app_client(DATABASE_URL) as client:
        nota_a = (
            await client.post("/api/notes", headers=a, json={"contenido": "Nota de A"})
        ).json()
        lista_a = (await client.post("/api/lists", headers=a, json={"nombre": "Compra A"})).json()
        item_a = (
            await client.post(
                f"/api/lists/{lista_a['id']}/items", headers=a, json={"texto": "leche"}
            )
        ).json()

        nota_b = (
            await client.post("/api/notes", headers=b, json={"contenido": "Nota de B"})
        ).json()
        lista_b = (await client.post("/api/lists", headers=b, json={"nombre": "Compra B"})).json()
        await client.post(f"/api/lists/{lista_b['id']}/items", headers=b, json={"texto": "huevos"})

        export_a = await client.get("/api/profile/export", headers=a)
        assert export_a.status_code == 200
        cuerpo_a = export_a.json()
        assert [nota["id"] for nota in cuerpo_a["notas"]] == [nota_a["id"]]
        assert [nota["contenido"] for nota in cuerpo_a["notas"]] == ["Nota de A"]
        assert [lista["nombre"] for lista in cuerpo_a["listas"]] == ["Compra A"]
        assert [elemento["texto"] for elemento in cuerpo_a["listas"][0]["elementos"]] == ["leche"]
        assert [elemento["id"] for elemento in cuerpo_a["listas"][0]["elementos"]] == [item_a["id"]]

        export_b = await client.get("/api/profile/export", headers=b)
        cuerpo_b = export_b.json()
        assert [nota["id"] for nota in cuerpo_b["notas"]] == [nota_b["id"]]
        assert [lista["nombre"] for lista in cuerpo_b["listas"]] == ["Compra B"]
        assert [elemento["texto"] for elemento in cuerpo_b["listas"][0]["elementos"]] == ["huevos"]

        borrar_a = await client.delete("/api/profile/memory", headers=a)
        assert borrar_a.status_code == 204
        assert (await client.get("/api/notes", headers=a)).json() == []
        assert (await client.get("/api/lists", headers=a)).json() == []
        assert (await client.get("/api/profile", headers=a)).status_code == 200
        export_a_vacio = (await client.get("/api/profile/export", headers=a)).json()
        assert export_a_vacio["notas"] == []
        assert export_a_vacio["listas"] == []

        assert [
            nota["contenido"] for nota in (await client.get("/api/notes", headers=b)).json()
        ] == ["Nota de B"]
        listas_b = (await client.get("/api/lists", headers=b)).json()
        assert [item["nombre"] for item in listas_b] == ["Compra B"]
        assert [elemento["texto"] for elemento in listas_b[0]["elementos"]] == ["huevos"]
        export_b_despues = (await client.get("/api/profile/export", headers=b)).json()
        assert [nota["id"] for nota in export_b_despues["notas"]] == [nota_b["id"]]
        assert [lista["nombre"] for lista in export_b_despues["listas"]] == ["Compra B"]
