import json
from typing import Any

import httpx
import pytest

from tests.fake_provider import ChatReply, FakeProvider, UsoFake

USO_POR_DEFECTO = {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18}


@pytest.fixture
def fake() -> Any:
    proveedor = FakeProvider()
    yield proveedor
    proveedor.close()


def _chunks_sse(texto: str) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    for linea in texto.splitlines():
        if not linea.startswith("data: "):
            continue
        dato = linea[len("data: ") :].strip()
        if dato == "[DONE]":
            continue
        chunks.append(json.loads(dato))
    return chunks


async def _pedir_chat(fake: FakeProvider, *, stream: bool, **extra: Any) -> httpx.Response:
    async with httpx.AsyncClient(base_url=fake.base_url, timeout=10.0) as client:
        return await client.post(
            "/chat/completions",
            json={
                "model": "gpt-4o-mini",
                "messages": [{"role": "user", "content": "hola"}],
                "stream": stream,
                **extra,
            },
        )


async def test_fake_provider_emite_usage_en_streaming_solo_si_se_solicita(
    fake: FakeProvider,
) -> None:
    fake.chat_replies.append(ChatReply(texto="Hola."))

    con_uso = await _pedir_chat(fake, stream=True, stream_options={"include_usage": True})
    assert con_uso.status_code == 200
    chunks = _chunks_sse(con_uso.text)
    assert chunks[-1]["choices"] == []
    assert chunks[-1]["usage"] == USO_POR_DEFECTO
    assert all("usage" not in chunk for chunk in chunks[:-1])
    assert any(
        chunk["choices"] and chunk["choices"][0]["delta"].get("content") == "Hola."
        for chunk in chunks
    )

    sin_pedir_uso = await _pedir_chat(fake, stream=True)
    chunks_sin = _chunks_sse(sin_pedir_uso.text)
    assert all("usage" not in chunk for chunk in chunks_sin)
    assert not any(chunk["choices"] == [] for chunk in chunks_sin)


async def test_fake_provider_usage_en_streaming_es_configurable_y_se_puede_omitir(
    fake: FakeProvider,
) -> None:
    fake.usage = UsoFake(entrada_tokens=5, salida_tokens=3)
    fake.chat_replies.append(ChatReply(texto="Hola."))
    configurable = await _pedir_chat(fake, stream=True, stream_options={"include_usage": True})
    assert _chunks_sse(configurable.text)[-1]["usage"] == {
        "prompt_tokens": 5,
        "completion_tokens": 3,
        "total_tokens": 8,
    }

    fake.usage = None
    fake.chat_replies.append(ChatReply(texto="Hola."))
    omitido = await _pedir_chat(fake, stream=True, stream_options={"include_usage": True})
    assert all("usage" not in chunk for chunk in _chunks_sse(omitido.text))


async def test_fake_provider_emite_usage_en_respuestas_no_streaming_y_estructuradas(
    fake: FakeProvider,
) -> None:
    normal = await _pedir_chat(fake, stream=False)
    assert normal.status_code == 200
    assert normal.json()["usage"] == USO_POR_DEFECTO

    fake.extraction_replies.append({"operaciones": []})
    estructurada = await _pedir_chat(
        fake,
        stream=False,
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "extraccion_recuerdos", "strict": True, "schema": {}},
        },
    )
    assert estructurada.status_code == 200
    assert estructurada.json()["usage"] == USO_POR_DEFECTO

    fake.usage = UsoFake(entrada_tokens=9, salida_tokens=4, total_tokens=20)
    configurable = await _pedir_chat(fake, stream=False)
    assert configurable.json()["usage"] == {
        "prompt_tokens": 9,
        "completion_tokens": 4,
        "total_tokens": 20,
    }

    fake.usage = None
    sin_uso = await _pedir_chat(fake, stream=False)
    assert "usage" not in sin_uso.json()


async def test_fake_provider_embeddings_y_transcripcion_reportan_uso_determinista(
    fake: FakeProvider,
) -> None:
    async with httpx.AsyncClient(base_url=fake.base_url, timeout=10.0) as client:
        embeddings = await client.post(
            "/embeddings", json={"model": "text-embedding-3-small", "input": ["uno", "dos"]}
        )
        assert embeddings.status_code == 200
        assert embeddings.json()["usage"] == {"prompt_tokens": 2, "total_tokens": 2}

        fake.usage = None
        embeddings_sin_uso = await client.post(
            "/embeddings", json={"model": "text-embedding-3-small", "input": ["uno"]}
        )
        assert "usage" not in embeddings_sin_uso.json()

        transcripcion = await client.post(
            "/audio/transcriptions", files={"file": ("turno.webm", b"audio", "audio/webm")}
        )
        assert transcripcion.status_code == 200
        assert "usage" not in transcripcion.json()

        fake.transcription_usage = {"input_tokens": 4, "output_tokens": 2, "total_tokens": 6}
        transcripcion_con_uso = await client.post(
            "/audio/transcriptions", files={"file": ("turno.webm", b"audio", "audio/webm")}
        )
        assert transcripcion_con_uso.json()["usage"] == {
            "input_tokens": 4,
            "output_tokens": 2,
            "total_tokens": 6,
        }


async def test_registro_del_proveedor_falso_conserva_herramientas_ofrecidas(
    fake: FakeProvider,
) -> None:
    herramientas = [
        {
            "type": "function",
            "function": {
                "name": "hora_fecha",
                "description": "Hora actual",
                "parameters": {"type": "object", "properties": {}},
            },
        }
    ]
    respuesta = await _pedir_chat(
        fake,
        stream=True,
        stream_options={"include_usage": True},
        tools=herramientas,
        tool_choice="auto",
    )
    assert respuesta.status_code == 200
    peticiones = fake.peticiones("/v1/chat/completions")
    assert len(peticiones) == 1
    assert peticiones[0]["json"]["tools"] == herramientas
    assert peticiones[0]["json"]["stream_options"] == {"include_usage": True}
