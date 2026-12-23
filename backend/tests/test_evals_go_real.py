"""Pruebas de contrato sin red del modo ``opencode-go`` (proveedor puente)."""

from __future__ import annotations

import io
import json
import threading
import time
import wave
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest

from evals import go_real
from evals.cli import main
from evals.esquema import recalcular_manifiesto
from evals.estadistica import ic_wilson_redondeado
from evals.grader import HerramientaObservada
from tests.upstream_go_simulado import UpstreamGoSimulado

CLAVE_GO_FALSA = "sk-go-fake-contrato"
CLAVE_PUENTE_FALSA = "sk-puente-fake"


@contextmanager
def _puente(
    up: UpstreamGoSimulado,
    *,
    presupuesto: float = 2.0,
    precio: dict[str, Any] | None = None,
) -> Iterator[go_real.ProveedorPuenteGo]:
    puente = go_real.ProveedorPuenteGo(
        clave=CLAVE_GO_FALSA,
        upstream_base_url=up.base_url,
        presupuesto_max_usd=presupuesto,
        precios=precio or go_real.cargar_precios(),
    )
    try:
        yield puente
    finally:
        puente.close()


@contextmanager
def _upstream() -> Iterator[UpstreamGoSimulado]:
    up = UpstreamGoSimulado()
    try:
        yield up
    finally:
        up.close()


def _sin_secretos(texto: str) -> None:
    assert CLAVE_GO_FALSA not in texto
    assert CLAVE_PUENTE_FALSA not in texto
    assert "authorization" not in texto.lower()
    assert "bearer" not in texto.lower()


def test_puente_reenvia_chat_streaming_con_sesion_y_usage_opencode() -> None:
    with _upstream() as up, _puente(up) as puente:
        up.list_cost_por_llamada = [0.000033]
        with httpx.Client(timeout=20) as cliente:
            respuesta = cliente.post(
                f"{puente.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {CLAVE_PUENTE_FALSA}",
                    "x-opencode-session": "vox-perfil-123-conv-456",
                },
                json={
                    "model": "deepseek-v4.1-flash",
                    "messages": [{"role": "user", "content": "Hola"}],
                    "stream": True,
                    "stream_options": {"include_usage": True},
                },
            )
        assert respuesta.status_code == 200
        assert respuesta.headers["content-type"].startswith("text/event-stream")
        assert "Hola, soy Vox." in respuesta.text
        assert "data: [DONE]" in respuesta.text

        (peticion,) = up.requests
        assert peticion["path"] == "/v1/chat/completions"
        cabeceras = peticion["headers"]
        assert cabeceras["authorization"] == f"Bearer {CLAVE_GO_FALSA}"
        assert cabeceras["user-agent"] == go_real.USER_AGENT_PUENTE
        assert cabeceras["x-opencode-session"] == "vox-perfil-123-conv-456"
        assert CLAVE_PUENTE_FALSA not in json.dumps(peticion)
        cuerpo = peticion["json"]
        assert cuerpo["model"] == "deepseek-v4.1-flash"
        assert cuerpo["stream"] is True
        assert cuerpo["stream_options"] == {"include_usage": True}
        assert cuerpo["max_tokens"] == go_real.TOPE_SALIDA_TOKENS_POR_DEFECTO
        assert cuerpo["messages"] == [{"role": "user", "content": "Hola"}]

        (llamada,) = puente.llamadas_todas()
        assert llamada["operacion"] == "chat"
        assert llamada["upstream"] is True
        assert llamada["stream"] is True
        assert llamada["status"] == 200
        assert llamada["modelo"] == "deepseek-v4.1-flash"
        assert llamada["modelo_respuesta"] == "deepseek-v4.1-flash"
        assert llamada["tokens"] == {
            "entrada": 37,
            "salida": 8,
            "total": 45,
            "disponible": True,
        }
        assert llamada["usage_opencode"]["billing_source"] == "go-plus"
        assert llamada["usage_opencode"]["list_cost"] == 0.000033
        assert llamada["list_cost_usd"] == 0.000033
        assert llamada["costo_usd"] == 0.000033
        assert llamada["sesion_opencode"] == "vox-perfil-123-conv-456"
        assert llamada["latencia_ms"] >= 0
        _sin_secretos(json.dumps(puente.llamadas_todas(), ensure_ascii=False))


def test_puente_reenvia_estructurado_no_streaming_y_sesion_estable_si_falta() -> None:
    with _upstream() as up, _puente(up) as puente:
        up.list_cost_por_llamada = [0.00002, 0.00001, 0.00003]
        cuerpo_estructurado = {
            "model": "deepseek-v4.1-flash",
            "messages": [{"role": "user", "content": "Extrae"}],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "extraccion_recuerdos",
                    "strict": True,
                    "schema": {"type": "object"},
                },
            },
        }
        with httpx.Client(timeout=20) as cliente:
            r1 = cliente.post(f"{puente.base_url}/chat/completions", json=cuerpo_estructurado)
            r2 = cliente.post(
                f"{puente.base_url}/chat/completions",
                json={
                    "model": "deepseek-v4.1-flash",
                    "messages": [{"role": "user", "content": "Resume"}],
                },
            )
            r3 = cliente.post(
                f"{puente.base_url}/responses",
                json={
                    "model": "deepseek-v4.1-flash",
                    "input": "busca",
                    "tools": [{"type": "web_search"}],
                },
            )
        assert r1.status_code == 200
        assert json.loads(r1.text)["choices"][0]["message"]["content"] == '{"operaciones": []}'
        assert r2.status_code == 200
        assert r3.status_code == 200

        sesiones = [p["headers"].get("x-opencode-session") for p in up.requests]
        assert len(sesiones) == 3
        assert all(isinstance(sesion, str) and sesion for sesion in sesiones)
        assert len(set(sesiones)) == 1
        for peticion in up.requests:
            assert peticion["headers"]["authorization"] == f"Bearer {CLAVE_GO_FALSA}"
            assert peticion["headers"]["user-agent"] == go_real.USER_AGENT_PUENTE
        cuerpo_forward = up.requests[0]["json"]
        assert cuerpo_forward["response_format"] == cuerpo_estructurado["response_format"]
        assert cuerpo_forward["max_tokens"] == go_real.TOPE_SALIDA_TOKENS_POR_DEFECTO
        assert up.requests[1]["json"]["max_tokens"] == go_real.TOPE_SALIDA_TOKENS_POR_DEFECTO
        assert up.requests[2]["json"]["max_output_tokens"] == go_real.TOPE_SALIDA_TOKENS_POR_DEFECTO

        llamadas = puente.llamadas_todas()
        assert [c["operacion"] for c in llamadas] == ["extraccion", "resumen", "busqueda_web"]
        assert [c["list_cost_usd"] for c in llamadas] == [0.00002, 0.00001, 0.00003]
        assert llamadas[2]["tokens"] == {
            "entrada": 20,
            "salida": 5,
            "total": 25,
            "disponible": True,
        }
        assert all(c["upstream"] is True for c in llamadas)
        _sin_secretos(json.dumps(llamadas, ensure_ascii=False))


def test_puente_audio_local_determinista_y_embeddings_al_upstream() -> None:
    with _upstream() as up, _puente(up) as puente:
        up.list_cost_por_llamada = [0.00000004, 0.00000005]
        puente.iniciar_caso(
            caso_id="caso-audio",
            repeticion=0,
            transcripcion="¿Qué hora es?",
            speech_seconds=0.1,
        )
        with httpx.Client(timeout=20) as cliente:
            remb1 = cliente.post(
                f"{puente.base_url}/embeddings",
                headers={"x-opencode-session": "vox-emb-1"},
                json={
                    "model": "text-embedding-3-small",
                    "input": ["hola"],
                    "dimensions": 1536,
                },
            )
            remb2 = cliente.post(
                f"{puente.base_url}/embeddings",
                json={
                    "model": "text-embedding-3-small",
                    "input": ["mundo"],
                    "dimensions": 1536,
                },
            )
            rtrans = cliente.post(
                f"{puente.base_url}/audio/transcriptions",
                files={"file": ("turno.wav", b"RIFF-audio-falso", "audio/wav")},
                data={"model": "fake-determinista", "language": "es"},
            )
            rvoz = cliente.post(
                f"{puente.base_url}/audio/speech",
                json={
                    "model": "fake-determinista",
                    "voice": "nova",
                    "input": "Hola.",
                    "response_format": "wav",
                },
            )
        assert remb1.status_code == 200
        datos_emb = remb1.json()
        assert datos_emb["model"] == "text-embedding-3-small"
        assert len(datos_emb["data"]) == 1
        assert len(datos_emb["data"][0]["embedding"]) == 1536
        assert remb2.status_code == 200
        assert rtrans.status_code == 200
        assert rtrans.json() == {"text": "¿Qué hora es?"}
        assert rvoz.status_code == 200
        assert rvoz.headers["content-type"] == "audio/wav"
        with wave.open(io.BytesIO(rvoz.content), "rb") as wav:
            assert wav.getnchannels() == 1
            assert wav.getsampwidth() == 2
            assert wav.getnframes() > 0

        assert [p["path"] for p in up.requests] == ["/v1/embeddings", "/v1/embeddings"]
        assert up.requests[0]["headers"]["authorization"] == f"Bearer {CLAVE_GO_FALSA}"
        assert up.requests[0]["headers"]["x-opencode-session"] == "vox-emb-1"
        assert up.requests[0]["json"] == {
            "model": "text-embedding-3-small",
            "input": ["hola"],
            "dimensions": 1536,
        }
        assert "x-opencode-session" not in up.requests[1]["headers"]

        llamadas = puente.llamadas_todas()
        assert [c["operacion"] for c in llamadas] == ["embeddings", "embeddings", "stt", "tts"]
        assert [c["upstream"] for c in llamadas] == [True, True, False, False]
        assert llamadas[0]["tokens"] == {
            "entrada": 2,
            "salida": 0,
            "total": 2,
            "disponible": True,
        }
        assert llamadas[0]["usage_opencode"]["billing_source"] == "go-plus"
        assert llamadas[0]["list_cost_usd"] == 0.00000004
        assert llamadas[2]["modelo"] == "fake-determinista"
        assert llamadas[2]["usage_opencode"] is None
        assert llamadas[2]["costo_usd"] == 0.0
        assert llamadas[3]["costo_usd"] == 0.0
        _sin_secretos(json.dumps(llamadas, ensure_ascii=False))


def test_puente_fault_injection_embeddings_extraccion_y_responses() -> None:
    with _upstream() as up, _puente(up) as puente:
        puente.iniciar_caso(
            caso_id="fallos",
            repeticion=0,
            transcripcion="Hola",
            fail_embeddings=True,
            extraction_mode="500",
            responses_mode="500",
        )
        with httpx.Client(timeout=20) as cliente:
            remb = cliente.post(
                f"{puente.base_url}/embeddings",
                json={"model": "text-embedding-3-small", "input": ["hola"]},
            )
            rext = cliente.post(
                f"{puente.base_url}/chat/completions",
                json={
                    "model": "deepseek-v4.1-flash",
                    "messages": [{"role": "user", "content": "extrae"}],
                    "response_format": {"type": "json_object"},
                },
            )
            rchat = cliente.post(
                f"{puente.base_url}/chat/completions",
                json={
                    "model": "deepseek-v4.1-flash",
                    "messages": [{"role": "user", "content": "hola"}],
                    "stream": True,
                    "stream_options": {"include_usage": True},
                },
            )
            rresp = cliente.post(
                f"{puente.base_url}/responses",
                json={"model": "deepseek-v4.1-flash", "input": "busca"},
            )
        assert remb.status_code == 500
        assert rext.status_code == 500
        assert rchat.status_code == 200
        assert rresp.status_code == 500
        assert [p["path"] for p in up.requests] == ["/v1/chat/completions"]
        assert up.requests[0]["json"]["stream"] is True

        llamadas = puente.llamadas_todas()
        assert [c["operacion"] for c in llamadas] == [
            "embeddings",
            "extraccion",
            "chat",
            "busqueda_web",
        ]
        assert [c["upstream"] for c in llamadas] == [False, False, True, False]
        assert llamadas[0]["fallo_inyectado"] == "fail_embeddings"
        assert llamadas[1]["fallo_inyectado"] == "extraction_mode"
        assert llamadas[3]["fallo_inyectado"] == "responses_mode"
        assert llamadas[0]["status"] == 500
        assert llamadas[0]["costo_usd"] == 0.0

        puente.iniciar_caso(caso_id="normal", repeticion=0, transcripcion="Hola")
        with httpx.Client(timeout=20) as cliente:
            remb2 = cliente.post(
                f"{puente.base_url}/embeddings",
                json={"model": "text-embedding-3-small", "input": ["hola"]},
            )
        assert remb2.status_code == 200
        assert len(up.requests) == 2


def test_puente_fault_injection_chat_mode_500_sin_upstream() -> None:
    with _upstream() as up, _puente(up) as puente:
        puente.iniciar_caso(
            caso_id="lat-005-fallido",
            repeticion=0,
            transcripcion="¿Qué hora es?",
            chat_mode="500",
        )
        with httpx.Client(timeout=20) as cliente:
            rchat = cliente.post(
                f"{puente.base_url}/chat/completions",
                json={
                    "model": "deepseek-v4.1-flash",
                    "messages": [{"role": "user", "content": "¿Qué hora es?"}],
                    "stream": True,
                    "stream_options": {"include_usage": True},
                },
            )
            rno_stream = cliente.post(
                f"{puente.base_url}/chat/completions",
                json={
                    "model": "deepseek-v4.1-flash",
                    "messages": [{"role": "user", "content": "extrae"}],
                },
            )
        assert rchat.status_code == 500
        assert rno_stream.status_code == 500
        assert up.requests == []
        llamadas = puente.llamadas_todas()
        assert [c["operacion"] for c in llamadas] == ["chat", "resumen"]
        assert [c["upstream"] for c in llamadas] == [False, False]
        assert [c["fallo_inyectado"] for c in llamadas] == ["chat_mode", "chat_mode"]
        assert [c["status"] for c in llamadas] == [500, 500]
        assert [c["costo_usd"] for c in llamadas] == [0.0, 0.0]
        _sin_secretos(json.dumps(llamadas, ensure_ascii=False))


def test_puente_presupuesto_aborta_antes_de_exceder_y_bloquea_tras_alcanzar_tope() -> None:
    with (
        _upstream() as up,
        _puente(up, presupuesto=0.001) as puente,
        httpx.Client(timeout=20) as cliente,
    ):
        respuesta = cliente.post(
            f"{puente.base_url}/chat/completions",
            json={
                "model": "deepseek-v4.1-flash",
                "messages": [{"role": "user", "content": "Hola"}],
                "stream": True,
            },
        )
        assert respuesta.status_code == 402
        assert respuesta.json()["error"]["code"] == "presupuesto_excedido"
        assert up.requests == []
        assert puente.presupuesto_agotado is True
        assert puente.gastado_usd == 0.0
        with pytest.raises(go_real.PresupuestoExcedidoError) as excinfo:
            puente.verificar_presupuesto()
        assert "presupuesto" in str(excinfo.value).lower()
        _sin_secretos(str(excinfo.value))
        (llamada,) = puente.llamadas_todas()
        assert llamada["bloqueada_por_presupuesto"] is True
        assert llamada["upstream"] is False
        assert llamada["status"] == 402

    with _upstream() as up:
        up.default_list_cost = 0.01
        with _puente(up, presupuesto=0.01) as puente:
            with httpx.Client(timeout=20) as cliente:
                r1 = cliente.post(
                    f"{puente.base_url}/chat/completions",
                    json={
                        "model": "deepseek-v4.1-flash",
                        "messages": [{"role": "user", "content": "Hola"}],
                    },
                )
                r2 = cliente.post(
                    f"{puente.base_url}/chat/completions",
                    json={
                        "model": "deepseek-v4.1-flash",
                        "messages": [{"role": "user", "content": "Otra"}],
                    },
                )
            assert r1.status_code == 200
            assert r2.status_code == 402
            assert len(up.requests) == 1
            assert puente.presupuesto_agotado is True
            assert puente.gastado_usd == pytest.approx(0.01)
            with pytest.raises(go_real.PresupuestoExcedidoError):
                puente.verificar_presupuesto()


def _chat_go(
    cliente: httpx.Client,
    puente: go_real.ProveedorPuenteGo,
    *,
    max_tokens: int = 3000,
    stream: bool = True,
) -> httpx.Response:
    cuerpo: dict[str, Any] = {
        "model": "deepseek-v4.1-flash",
        "messages": [{"role": "user", "content": "Hola"}],
        "max_tokens": max_tokens,
    }
    if stream:
        cuerpo["stream"] = True
    return cliente.post(f"{puente.base_url}/chat/completions", json=cuerpo)


def test_puente_modelo_sin_precio_usa_reserva_conservadora_y_bloquea_si_no_cabe() -> None:
    assert go_real.RESERVA_CONSERVADORA_USD_POR_MILLON > 0
    cuerpo = {"model": "text-embedding-3-small", "input": ["hola"]}
    with (
        _upstream() as up,
        _puente(up, presupuesto=0.00002) as puente,
        httpx.Client(timeout=20) as cliente,
    ):
        respuesta = cliente.post(f"{puente.base_url}/embeddings", json=cuerpo)
        assert respuesta.status_code == 402
        assert respuesta.json()["error"]["code"] == "presupuesto_excedido"
        assert up.requests == []
        assert puente.presupuesto_agotado is True
        assert puente.gastado_usd == 0.0
        (bloqueada,) = puente.llamadas_todas()
        assert bloqueada["bloqueada_por_presupuesto"] is True
        assert bloqueada["costo_usd"] == 0.0

    with (
        _upstream() as up,
        _puente(up, presupuesto=0.001) as puente,
        httpx.Client(timeout=20) as cliente,
    ):
        up.default_list_cost = 0.000012
        respuesta = cliente.post(f"{puente.base_url}/embeddings", json=cuerpo)
        assert respuesta.status_code == 200
        (llamada,) = puente.llamadas_todas()
        assert llamada["list_cost_usd"] == 0.000012
        assert llamada["costo_usd"] == 0.000012
        assert puente.gastado_usd == pytest.approx(0.000012)


def test_puente_presupuesto_reserva_concurrente_no_supera_tope() -> None:
    resultados: list[httpx.Response] = []

    def primera(puente: go_real.ProveedorPuenteGo) -> None:
        with httpx.Client(timeout=20) as cliente:
            resultados.append(_chat_go(cliente, puente, max_tokens=3000, stream=True))

    with (
        _upstream() as up,
        _puente(up, presupuesto=0.0025) as puente,
        httpx.Client(timeout=20) as cliente,
    ):
        up.default_list_cost = 0.0001
        up.chat_stream_guiones = [
            {"texto": "Hola", "fragmentos": ["Hola", " soy Vox."], "retraso": 0.8}
        ]
        hilo = threading.Thread(target=primera, args=(puente,))
        hilo.start()
        limite = time.monotonic() + 5.0
        while len(up.requests) < 1 and time.monotonic() < limite:
            time.sleep(0.02)
        assert len(up.requests) == 1
        segunda = _chat_go(cliente, puente, max_tokens=3000, stream=True)
        hilo.join(timeout=10)
        assert not hilo.is_alive()
        assert resultados[0].status_code == 200
        assert segunda.status_code == 402
        assert segunda.json()["error"]["code"] == "presupuesto_excedido"
        assert [peticion["path"] for peticion in up.requests] == ["/v1/chat/completions"]
        assert puente.gastado_usd == pytest.approx(0.0001)
        assert puente.presupuesto_agotado is True
        assert sorted(c["status"] for c in puente.llamadas_todas()) == [200, 402]


def test_puente_reconcilia_reserva_con_list_cost_real_y_libera_el_resto() -> None:
    with (
        _upstream() as up,
        _puente(up, presupuesto=0.0020) as puente,
        httpx.Client(timeout=20) as cliente,
    ):
        up.default_list_cost = 0.0001
        r1 = _chat_go(cliente, puente, max_tokens=3000, stream=False)
        assert r1.status_code == 200
        assert puente.gastado_usd == pytest.approx(0.0001)
        assert puente.reservado_usd == 0.0
        r2 = _chat_go(cliente, puente, max_tokens=3000, stream=False)
        assert r2.status_code == 200
        assert len(up.requests) == 2
        assert puente.gastado_usd == pytest.approx(0.0002)
        assert puente.presupuesto_agotado is False
        llamadas = puente.llamadas_todas()
        assert [c["list_cost_usd"] for c in llamadas] == [0.0001, 0.0001]
        assert [c["costo_usd"] for c in llamadas] == [0.0001, 0.0001]


def test_puente_sin_usage_consume_reserva_conservadora_y_bloquea_la_siguiente() -> None:
    with (
        _upstream() as up,
        _puente(up, presupuesto=0.0025) as puente,
        httpx.Client(timeout=20) as cliente,
    ):
        up.incluir_usage = False
        r1 = _chat_go(cliente, puente, max_tokens=3000, stream=True)
        assert r1.status_code == 200
        assert 0.0017 < puente.gastado_usd < 0.0020
        (llamada,) = puente.llamadas_todas()
        assert llamada["upstream"] is True
        assert llamada["costo_usd"] is None
        assert llamada["list_cost_usd"] is None
        assert llamada["tokens"]["disponible"] is False
        uso = go_real.resumen_uso_proveedor(puente.llamadas_todas(), presupuesto_max_usd=0.0025)
        assert uso["totales"]["costo_usd"] is None
        r2 = _chat_go(cliente, puente, max_tokens=3000, stream=False)
        assert r2.status_code == 402
        assert len(up.requests) == 1
        assert [c["status"] for c in puente.llamadas_todas()] == [200, 402]


def test_puente_fallo_de_transporte_consume_reserva_conservadora() -> None:
    puente = go_real.ProveedorPuenteGo(
        clave=CLAVE_GO_FALSA,
        upstream_base_url="http://127.0.0.1:1/v1",
        presupuesto_max_usd=0.0025,
        precios=go_real.cargar_precios(),
    )
    try:
        with httpx.Client(timeout=20) as cliente:
            r1 = _chat_go(cliente, puente, max_tokens=3000, stream=False)
            assert r1.status_code == 502
            assert 0.0017 < puente.gastado_usd < 0.0020
            (llamada,) = puente.llamadas_todas()
            assert llamada["status"] == 502
            assert llamada["costo_usd"] is None
            r2 = _chat_go(cliente, puente, max_tokens=3000, stream=False)
            assert r2.status_code == 402
            assert [c["status"] for c in puente.llamadas_todas()] == [502, 402]
    finally:
        puente.close()


def test_precios_versionados_y_estimacion() -> None:
    precios = go_real.cargar_precios()
    assert precios["fecha"] == "2026-12-21"
    assert precios["fuente"]
    assert go_real.precio_modelo(precios, "deepseek-v4.1-flash") == (0.15, 0.6)
    assert go_real.precio_modelo(precios, "text-embedding-3-small") == (None, None)
    assert go_real.estimar_costo_tokens(
        precios, "deepseek-v4.1-flash", entrada=1_000_000, salida=1_000_000
    ) == pytest.approx(0.75)
    assert (
        go_real.estimar_costo_tokens(precios, "text-embedding-3-small", entrada=1000, salida=0)
        is None
    )
    assert go_real.estimar_costo_tokens(precios, "modelo-desconocido", entrada=1, salida=1) is None


def test_clave_desde_entorno_y_env_local_sin_mostrarla(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archivo = tmp_path / ".env.local"
    archivo.write_text(
        "# comentario\nOPENCODE_API_KEY=sk-ficticia-local\nOTRA=1\n", encoding="utf-8"
    )
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    monkeypatch.setenv("OPENCODE_ENV_LOCAL", str(archivo))
    assert go_real.buscar_clave_opencode_go() == "sk-ficticia-local"
    assert go_real.leer_clave_opencode_go() == "sk-ficticia-local"

    monkeypatch.setenv("OPENCODE_API_KEY", "sk-ficticia-entorno")
    assert go_real.leer_clave_opencode_go() == "sk-ficticia-entorno"

    vacio = tmp_path / "vacio.env"
    vacio.write_text("", encoding="utf-8")
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    monkeypatch.setenv("OPENCODE_ENV_LOCAL", str(vacio))
    with pytest.raises(go_real.ClaveGoAusente) as excinfo:
        go_real.leer_clave_opencode_go()
    assert "pendiente de clave OpenCode Go" in str(excinfo.value)


def test_cli_sin_clave_estado_pendiente_sin_tocar_base_ni_resultado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    vacio = tmp_path / "vacio.env"
    vacio.write_text("", encoding="utf-8")
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    monkeypatch.setenv("OPENCODE_ENV_LOCAL", str(vacio))
    salida = tmp_path / "no-debe-existir.json"
    codigo = main(
        [
            "run",
            "--banco",
            "tool_calling",
            "--modo",
            "opencode-go",
            "--salida",
            str(salida),
        ]
    )
    assert codigo == 1
    assert not salida.exists()
    capturado = capsys.readouterr()
    assert "pendiente de clave OpenCode Go" in capturado.err
    assert "Traceback" not in capturado.err


def test_grader_memoria_equivalente_acepta_parafrasis_y_mantiene_estricto_contadores() -> None:
    from evals.memoria import (
        ObservacionEscenario,
        PasoObservadoMemoria,
        evaluar_escenario_memoria,
    )

    caso: dict[str, Any] = {
        "id": "mem-sintetico",
        "categoria": "guardar_explicito",
        "esperado": {
            "turnos": [
                {
                    "estado": "completado",
                    "herramientas": [
                        {
                            "nombre": "recuerdo",
                            "argumentos": {
                                "accion": "guardar",
                                "contenido": "El Usuario se llama Ana",
                            },
                            "resultado": {"ok": True},
                        }
                    ],
                }
            ],
            "recuerdos": {
                "A": {
                    "exactos": ["El Usuario se llama Ana"],
                    "cantidad": 1,
                    "criticos": [{"contiene": "Ana", "critico": True}],
                    "no_contiene": ["Marta"],
                }
            },
            "prompt": [
                {
                    "turno": 0,
                    "perfil": "A",
                    "contiene": ["El Usuario se llama Ana"],
                    "no_contiene": ["Marta"],
                }
            ],
            "metricas": [
                {
                    "turno": 0,
                    "perfil": "A",
                    "modo_recuperacion": "vectorial",
                    "recuerdos_inyectados": 1,
                }
            ],
        },
    }

    def observacion(
        contenido: str = "Ana",
        *,
        argumento: str = "Ana",
        prompt: list[str] | None = None,
        extra_recuerdos: list[dict[str, Any]] | None = None,
    ) -> ObservacionEscenario:
        herramienta = HerramientaObservada(
            nombre="recuerdo",
            call_id="call_1",
            ok=True,
            error=None,
            argumentos={"accion": "guardar", "contenido": argumento},
            resultado={"ok": True},
        )
        recuerdos = [{"id": "id-1", "contenido": contenido, "critico": True}]
        if extra_recuerdos:
            recuerdos.extend(extra_recuerdos)
        paso = PasoObservadoMemoria(
            indice=0,
            perfil="A",
            estado_turno="completado",
            eventos=[{"type": "assistant.done", "status": "completado"}],
            turn_metrics={
                "estado": "completado",
                "modo_recuperacion": "vectorial",
                "recuerdos_inyectados": 1,
                "contexto_ms": 12.5,
            },
            herramientas=[herramienta],
            prompt_recuerdos=prompt if prompt is not None else ["Ana"],
            prompt_encontrado=True,
        )
        return ObservacionEscenario(pasos=[paso], recuerdos_finales={"A": recuerdos})

    parafraseada = observacion()
    literal = evaluar_escenario_memoria(caso, parafraseada)
    assert literal.errores
    equivalente = go_real.evaluar_escenario_memoria_equivalente(caso, parafraseada)
    assert equivalente.errores == ()
    assert equivalente.contaminacion_perfiles == 0
    assert equivalente.duplicados_residuales == 0

    with_old = observacion(
        extra_recuerdos=[{"id": "id-2", "contenido": "El Usuario se llama Marta", "critico": True}]
    )
    resultado_old = go_real.evaluar_escenario_memoria_equivalente(caso, with_old)
    assert any("no deberia" in error for error in resultado_old.errores)
    assert any("cantidad esperada" in error for error in resultado_old.errores)


def test_grader_memoria_equivalente_ignora_roles_y_verbos_genericos_en_ingles() -> None:
    from evals.memoria import ObservacionEscenario, PasoObservadoMemoria

    caso: dict[str, Any] = {
        "id": "mem-en",
        "categoria": "guardar_explicito",
        "esperado": {
            "turnos": [
                {
                    "estado": "completado",
                    "herramientas": [
                        {
                            "nombre": "recuerdo",
                            "argumentos": {
                                "accion": "guardar",
                                "contenido": "The user prefers green tea",
                            },
                            "resultado": {"ok": True},
                        }
                    ],
                }
            ],
            "recuerdos": {
                "A": {
                    "exactos": ["The user prefers green tea"],
                    "cantidad": 1,
                }
            },
            "prompt": [],
            "metricas": [],
        },
    }
    paso = PasoObservadoMemoria(
        indice=0,
        perfil="A",
        estado_turno="completado",
        eventos=[{"type": "assistant.done", "status": "completado"}],
        turn_metrics={"estado": "completado"},
        herramientas=[
            HerramientaObservada(
                nombre="recuerdo",
                call_id="c1",
                ok=True,
                argumentos={
                    "accion": "guardar",
                    "contenido": "El usuario prefiere el té verde (green tea).",
                },
            )
        ],
        prompt_recuerdos=[],
        prompt_encontrado=False,
    )
    observacion = ObservacionEscenario(
        pasos=[paso],
        recuerdos_finales={
            "A": [
                {
                    "id": "r1",
                    "contenido": "El usuario prefiere el té verde (green tea).",
                    "critico": False,
                }
            ]
        },
    )
    assert go_real.evaluar_escenario_memoria_equivalente(caso, observacion).errores == ()


def test_grader_memoria_equivalente_cuenta_contaminacion_entre_perfiles_estricta() -> None:
    from evals.memoria import ObservacionEscenario, PasoObservadoMemoria

    caso: dict[str, Any] = {
        "id": "mem-contaminacion",
        "categoria": "aislar_perfiles",
        "esperado": {
            "turnos": [
                {"estado": "completado", "herramientas": []},
                {"estado": "completado", "herramientas": []},
            ],
            "recuerdos": {
                "A": {"exactos": ["Vive en Madrid"], "cantidad": 1},
                "B": {"exactos": ["Vive en Barcelona"], "cantidad": 1},
            },
            "prompt": [
                {"turno": 0, "perfil": "A", "contiene": ["Vive en Madrid"]},
                {"turno": 1, "perfil": "B", "contiene": ["Vive en Barcelona"]},
            ],
            "metricas": [
                {"turno": 0, "perfil": "A", "modo_recuperacion": "vectorial"},
                {"turno": 1, "perfil": "B", "modo_recuperacion": "vectorial"},
            ],
        },
    }

    def paso(indice: int, perfil: str, prompt: list[str]) -> PasoObservadoMemoria:
        return PasoObservadoMemoria(
            indice=indice,
            perfil=perfil,
            estado_turno="completado",
            eventos=[{"type": "assistant.done", "status": "completado"}],
            turn_metrics={"estado": "completado", "modo_recuperacion": "vectorial"},
            herramientas=[],
            prompt_recuerdos=prompt,
            prompt_encontrado=True,
        )

    observacion = ObservacionEscenario(
        pasos=[
            paso(0, "A", ["Vive en Madrid", "Vive en Barcelona"]),
            paso(1, "B", ["Vive en Barcelona"]),
        ],
        recuerdos_finales={
            "A": [
                {"id": "mismo-id", "contenido": "Vive en Madrid", "critico": False},
                {"id": "id-b", "contenido": "Vive en Barcelona", "critico": False},
            ],
            "B": [
                {"id": "mismo-id", "contenido": "Vive en Barcelona", "critico": False},
            ],
        },
    )
    resultado = go_real.evaluar_escenario_memoria_equivalente(caso, observacion)
    assert resultado.contaminacion_perfiles >= 1
    assert any("contaminacion" in error.lower() for error in resultado.errores)


def _banco_go_sintetico(tmp_path: Path) -> Path:
    ruta = tmp_path / "tool_calling_go.json"
    banco = {
        "schema_version": 1,
        "banco": "tool_calling",
        "version": 1,
        "descripcion": "Banco sintetico de contrato para modo opencode-go",
        "casos": [
            {
                "id": "go-e2e-sin-herramienta",
                "categoria": "sin_herramienta",
                "idioma": "es",
                "enunciado": "Hola",
                "esperado": {
                    "herramientas": [],
                    "sin_herramientas": True,
                    "estado_turno": "completado",
                    "pasos_max": 1,
                    "texto_no_vacio": True,
                    "texto_contiene": "texto guionado que el modelo real no dice",
                },
                "guion_fake": {"chat_replies": [{"texto": "Hola, soy Vox."}]},
            }
        ],
    }
    ruta.write_text(json.dumps(banco, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    recalcular_manifiesto(ruta)
    return ruta


def test_cli_e2e_opencode_go_contra_upstream_simulado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta_banco = _banco_go_sintetico(tmp_path)
    salida = tmp_path / "resultado-go.json"
    monkeypatch.setenv("OPENCODE_API_KEY", "sk-go-fake-e2e")
    monkeypatch.delenv("OPENCODE_ENV_LOCAL", raising=False)
    with _upstream() as up:
        up.list_cost_por_llamada = [4e-8, 1.2e-5, 1.05e-5]
        monkeypatch.setenv("OPENCODE_GO_BASE_URL", up.base_url)
        codigo = main(
            [
                "run",
                "--banco",
                str(ruta_banco),
                "--modo",
                "opencode-go",
                "--salida",
                str(salida),
                "--presupuesto-max-usd",
                "2.0",
            ]
        )
        consola = capsys.readouterr()
        assert codigo == 0, consola.out + consola.err
        assert "Grader literal: 0/1 (criterio equivalencia: 1/1)" in consola.out
        texto = salida.read_text(encoding="utf-8")
        datos: dict[str, Any] = json.loads(texto)
        assert "sk-go-fake-e2e" not in texto
        assert "sk-puente-fake" not in texto
        assert "authorization" not in texto.lower()
        assert "bearer" not in texto.lower()

        assert datos["modo"] == "opencode-go"
        assert datos["proveedor"] == "opencode-go"
        assert datos["modelos"] == {
            "chat": "deepseek-v4.1-flash",
            "stt": "fake-determinista",
            "tts": "fake-determinista",
            "embeddings": "text-embedding-3-small",
        }
        assert datos["configuracion"]["presupuesto_max_usd"] == 2.0
        assert datos["configuracion"]["tope_salida_tokens"] == 4096
        assert datos["configuracion"]["audio"] == "fake-determinista"

        resumen = datos["resumen"]
        assert resumen["n"] == 1
        assert resumen["aciertos"] == 1
        expected_cost = 4e-8 + 1.2e-5 + 1.05e-5
        assert resumen["costo_usd"] == pytest.approx(expected_cost)
        assert resumen["tokens"] == {
            "entrada": 89,
            "salida": 18,
            "total": 107,
            "disponible": True,
        }
        assert datos["por_categoria"]["sin_herramienta"]["costo_usd"] == pytest.approx(
            expected_cost
        )
        caso = datos["casos"][0]
        assert caso["passed"] is True
        assert caso["estado"] == "ok"
        assert caso["errores"] == []
        assert caso["criterio_grader"] == go_real.CRITERIO_TOOL_CALLING_REAL
        assert caso["grader_literal"]["passed"] is False
        assert any(
            "no contiene" in error and "texto guionado" in error
            for error in caso["grader_literal"]["errores"]
        )
        assert resumen["aciertos_literal"] == 0
        assert resumen["exactitud_literal"] == 0.0
        assert resumen["ic95_wilson_literal"] == ic_wilson_redondeado(0, 1)
        assert datos["grader_real"]["criterio"] == go_real.CRITERIO_TOOL_CALLING_REAL
        assert datos["grader_real"]["aciertos"] == 1
        assert datos["grader_real"]["aciertos_literal"] == 0
        assert datos["grader_real"]["n"] == 1
        assert datos["por_categoria"]["sin_herramienta"]["aciertos_literal"] == 0
        assert datos["por_categoria"]["sin_herramienta"]["exactitud_literal"] == 0.0
        assert caso["costo_usd"] == pytest.approx(expected_cost)
        assert caso["tokens"]["total"] == 107

        uso = datos["uso_proveedor"]
        operaciones = [llamada["operacion"] for llamada in uso["por_llamada"]]
        assert operaciones == ["stt", "embeddings", "chat", "tts", "extraccion"]
        assert uso["totales"]["llamadas_upstream"] == 3
        assert uso["totales"]["llamadas_locales"] == 2
        assert uso["totales"]["list_cost_usd"] == pytest.approx(expected_cost)
        assert uso["totales"]["costo_usd"] == pytest.approx(expected_cost)
        assert uso["totales"]["billing_source"] == "go-plus"
        assert uso["por_modelo"]["deepseek-v4.1-flash"]["llamadas"] == 2
        assert uso["por_modelo"]["text-embedding-3-small"]["llamadas"] == 1
        assert uso["por_modelo"]["fake-determinista"]["llamadas"] == 2
        assert uso["por_llamada"][1]["usage_opencode"]["billing_source"] == "go-plus"
        assert uso["por_llamada"][0]["upstream"] is False
        assert uso["por_llamada"][0]["costo_usd"] == 0.0
        _sin_secretos(json.dumps(uso, ensure_ascii=False))

        assert [p["path"] for p in up.requests] == [
            "/v1/embeddings",
            "/v1/chat/completions",
            "/v1/chat/completions",
        ]
        for peticion in up.requests:
            assert peticion["headers"]["authorization"] == "Bearer sk-go-fake-e2e"
            assert peticion["headers"]["user-agent"] == go_real.USER_AGENT_PUENTE
        sesiones = [p["headers"].get("x-opencode-session") for p in up.requests]
        assert all(isinstance(sesion, str) and sesion.startswith("vox-") for sesion in sesiones)
        assert sesiones[1] == sesiones[2]
        chat = up.requests[1]["json"]
        assert chat["model"] == "deepseek-v4.1-flash"
        assert chat["stream"] is True
        assert chat["stream_options"] == {"include_usage": True}
        assert chat["max_tokens"] == 4096
        extraccion = up.requests[2]["json"]
        assert extraccion["model"] == "deepseek-v4.1-flash"
        assert extraccion["response_format"]["type"] == "json_schema"
        assert extraccion["max_tokens"] == 4096
        assert all("sk-puente-fake" not in json.dumps(p) for p in up.requests)

        assert main(["tablas", str(salida)]) == 0
        tablas = capsys.readouterr().out
        assert "opencode-go (real: chat+embeddings; audio falso)" in tablas
        assert "sin_herramienta" in tablas
        assert "no disponible" not in tablas.split("| Modo |")[1].split("\n")[2]


def test_cli_e2e_opencode_go_presupuesto_aborta_sin_guardar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta_banco = _banco_go_sintetico(tmp_path)
    salida = tmp_path / "resultado-abortado.json"
    monkeypatch.setenv("OPENCODE_API_KEY", "sk-go-fake-e2e")
    monkeypatch.delenv("OPENCODE_ENV_LOCAL", raising=False)
    with _upstream() as up:
        monkeypatch.setenv("OPENCODE_GO_BASE_URL", up.base_url)
        codigo = main(
            [
                "run",
                "--banco",
                str(ruta_banco),
                "--modo",
                "opencode-go",
                "--salida",
                str(salida),
                "--presupuesto-max-usd",
                "0.0001",
            ]
        )
        capturado = capsys.readouterr()
        assert codigo == 1
        assert not salida.exists()
        assert "presupuesto" in capturado.err.lower()
        assert [p["path"] for p in up.requests] == ["/v1/embeddings"]
        assert "sk-go-fake-e2e" not in capturado.err
