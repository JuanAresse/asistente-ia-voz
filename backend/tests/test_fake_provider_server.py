"""Pruebas del endpoint `/__peticiones` del Proveedor falso para las evals E2E."""

from __future__ import annotations

import json
import urllib.request
from typing import Any

from tests.fake_provider_server import E2EProvider


def _post(url: str, datos: dict[str, object]) -> Any:
    peticion = urllib.request.Request(
        url,
        data=json.dumps(datos).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(peticion, timeout=5) as respuesta:
        return json.loads(respuesta.read().decode("utf-8"))


def test_peticiones_registra_filtra_y_vacia_peticiones() -> None:
    proveedor = E2EProvider(port=0)
    try:
        origen = proveedor.origin
        assert _post(
            f"{origen}/__script",
            {"transcriptions": ["hola"], "chat_replies": [{"texto": "Hola."}]},
        ) == {"ok": True}
        respuesta = _post(
            f"{origen}/v1/chat/completions",
            {"model": "fake-model", "messages": [{"role": "user", "content": "hola"}]},
        )
        assert isinstance(respuesta["choices"], list)
        assert respuesta["choices"][0]["message"]["content"] == "ok"

        listado = _post(f"{origen}/__peticiones", {"ruta": "/v1/chat/completions"})
        peticiones = listado["peticiones"]
        assert isinstance(peticiones, list) and len(peticiones) == 1
        assert peticiones[0]["path"] == "/v1/chat/completions"
        assert peticiones[0]["json"]["messages"][0]["content"] == "hola"

        filtrado = _post(f"{origen}/__peticiones", {"ruta": "/v1/embeddings"})
        assert filtrado == {"peticiones": []}

        vaciado = _post(f"{origen}/__peticiones", {"vaciar": True})
        assert isinstance(vaciado["peticiones"], list) and len(vaciado["peticiones"]) == 1
        assert _post(f"{origen}/__peticiones", {}) == {"peticiones": []}
    finally:
        proveedor.close()
