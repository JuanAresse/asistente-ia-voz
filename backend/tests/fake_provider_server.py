"""Servidor independiente del Proveedor falso para las pruebas E2E y demostraciones locales.

Uso: python -m tests.fake_provider_server  (escucha en 127.0.0.1:8787 por defecto)

Las pruebas E2E pueden guionizar las próximas respuestas con `POST /__script`, por ejemplo:
`{"transcriptions": ["abre youtube"], "chat_replies": [{"tool_calls": [...]}, {"texto": "..."}]}`.
"""

import json
import os
import time
from http.server import BaseHTTPRequestHandler
from typing import Any

from tests.fake_provider import ChatReply, FakeProvider, ResponsesReply, UsoFake, _wav_de_prueba


def _chat_reply_desde_guion(datos: dict[str, Any]) -> ChatReply:
    tool_calls = list(datos.get("tool_calls", []))
    texto = str(datos["texto"]) if "texto" in datos else ("" if tool_calls else "Hola, soy Vox.")
    return ChatReply(
        texto=texto,
        retraso=float(datos.get("retraso", 0.0)),
        piezas=datos.get("piezas"),
        tool_calls=tool_calls,
    )


def _responses_reply_desde_guion(datos: dict[str, Any]) -> ResponsesReply:
    fuentes: list[dict[str, str]] = []
    for fuente in datos.get("fuentes", []):
        if isinstance(fuente, dict):
            url = str(fuente.get("url") or "").strip()
            if url:
                fuentes.append({"titulo": str(fuente.get("titulo") or url), "url": url})
    return ResponsesReply(
        texto=str(datos.get("texto", "Resultado de búsqueda web falso.")),
        fuentes=fuentes,
    )


class E2EProvider(FakeProvider):
    """Proveedor falso con transcripción por defecto cuando no hay guion encolado."""

    def _transcripcion(self, handler: BaseHTTPRequestHandler) -> None:
        with self._lock:
            texto = self.transcriptions.pop(0) if self.transcriptions else "hola vox"
        self._send_json(handler, 200, {"text": texto})

    def _handle(self, handler: BaseHTTPRequestHandler, raw: bytes) -> None:
        ruta = handler.path.split("?", 1)[0]
        if ruta == "/__script":
            self._guionizar(handler, raw)
            return
        if ruta == "/__peticiones":
            self._peticiones(handler, raw)
            return
        super()._handle(handler, raw)

    def _peticiones(self, handler: BaseHTTPRequestHandler, raw: bytes) -> None:
        try:
            datos: object = json.loads(raw.decode("utf-8")) if raw else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(handler, 400, {"error": "JSON no válido"})
            return
        if not isinstance(datos, dict):
            self._send_json(handler, 400, {"error": "Se esperaba un objeto JSON"})
            return
        ruta = datos.get("ruta")
        filtro = ruta if isinstance(ruta, str) and ruta else None
        with self._lock:
            peticiones = [
                {
                    "method": peticion.get("method"),
                    "path": peticion.get("path"),
                    "json": peticion.get("json"),
                }
                for peticion in self.requests
                if filtro is None or peticion.get("path") == filtro
            ]
            if datos.get("vaciar") is True:
                self.requests.clear()
        self._send_json(handler, 200, {"peticiones": peticiones})

    def _guionizar(self, handler: BaseHTTPRequestHandler, raw: bytes) -> None:
        try:
            datos: object = json.loads(raw.decode("utf-8")) if raw else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(handler, 400, {"error": "JSON no válido"})
            return
        if not isinstance(datos, dict):
            self._send_json(handler, 400, {"error": "Se esperaba un objeto JSON"})
            return
        with self._lock:
            self.mode = str(datos.get("mode", "ok"))
            modos_por_ruta = datos.get("mode_por_ruta", {})
            self.mode_por_ruta = (
                {str(ruta): str(modo) for ruta, modo in modos_por_ruta.items()}
                if isinstance(modos_por_ruta, dict)
                else {}
            )
            self.delay_seconds = float(datos.get("delay_seconds", 0.0))
            self.speech_delay_seconds = float(datos.get("speech_delay_seconds", 0.0))
            duracion_habla = max(0.05, float(datos.get("speech_seconds", 0.15)))
            self.speech_wav = _wav_de_prueba(duracion=duracion_habla, tasa=16000)
            self.transcriptions = [str(texto) for texto in datos.get("transcriptions", [])]
            self.chat_replies = [
                _chat_reply_desde_guion(reply)
                for reply in datos.get("chat_replies", [])
                if isinstance(reply, dict)
            ]
            self.responses_replies = [
                _responses_reply_desde_guion(reply)
                for reply in datos.get("responses_replies", [])
                if isinstance(reply, dict)
            ]
            responses_mode = datos.get("responses_mode")
            self.responses_mode = str(responses_mode) if responses_mode else None
            self.responses_delay_seconds = float(datos.get("responses_delay_seconds", 0.0))
            self.completion_replies = [str(texto) for texto in datos.get("completion_replies", [])]
            self.extraction_replies = list(datos.get("extraction_replies", []))
            self.extraction_mode = datos.get("extraction_mode")
            self.embedding_replies = [
                [float(valor) for valor in vector]
                for vector in datos.get("embedding_replies", [])
                if isinstance(vector, list)
            ]
            self.embedding_map = {
                str(texto): [float(valor) for valor in vector]
                for texto, vector in (
                    datos.get("embedding_map", {}).items()
                    if isinstance(datos.get("embedding_map"), dict)
                    else []
                )
                if isinstance(vector, list)
            }
            self.fail_embeddings = bool(datos.get("fail_embeddings", False))
            if "usage" in datos:
                uso = datos.get("usage")
                if isinstance(uso, dict):
                    total = uso.get("total_tokens")
                    self.usage = UsoFake(
                        entrada_tokens=int(uso.get("entrada_tokens", 11)),
                        salida_tokens=int(uso.get("salida_tokens", 7)),
                        total_tokens=int(total) if total is not None else None,
                    )
                elif uso is None:
                    self.usage = None
            if "transcription_usage" in datos:
                crudo = datos.get("transcription_usage")
                self.transcription_usage = (
                    {str(clave): int(valor) for clave, valor in crudo.items()}
                    if isinstance(crudo, dict)
                    else None
                )
        self._send_json(handler, 200, {"ok": True})


def main() -> None:
    host = os.environ.get("FAKE_PROVIDER_HOST", "127.0.0.1")
    puerto = int(os.environ.get("FAKE_PROVIDER_PORT", "8787"))
    proveedor = E2EProvider(port=puerto, host=host)
    print(f"Proveedor falso escuchando en {proveedor.base_url}", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        proveedor.close()


if __name__ == "__main__":
    main()
