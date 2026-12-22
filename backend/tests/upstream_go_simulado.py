"""Upstream simulado local de OpenCode Go para pruebas de contrato sin red."""

from __future__ import annotations

import json
import threading
from collections.abc import Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class UpstreamGoSimulado:
    """Imita el endpoint OpenAI-compatible de OpenCode Go y registra cada peticion."""

    def __init__(self, host: str = "127.0.0.1", port: int = 0) -> None:
        self.requests: list[dict[str, Any]] = []
        self.chat_stream_texto = "Hola, soy Vox."
        self.chat_json_texto = '{"operaciones": []}'
        self.default_list_cost = 0.000012
        self.list_cost_por_llamada: list[float] = []
        self.billing_source = "go-plus"
        self.responses_texto = "respuesta simulada"
        self._lock = threading.Lock()
        sim = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def do_POST(self) -> None:
                largo = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(largo) if largo > 0 else b""
                sim._atender(self, raw)

        self._server = ThreadingHTTPServer((host, port), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def origin(self) -> str:
        direccion = self._server.server_address
        host = direccion[0]
        puerto = direccion[1]
        if not isinstance(host, str):
            raise TypeError("El upstream simulado debe escuchar en una direccion de texto")
        return f"http://{host}:{puerto}"

    @property
    def base_url(self) -> str:
        return f"{self.origin}/v1"

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=2)

    def _siguiente_costo(self) -> float:
        with self._lock:
            if self.list_cost_por_llamada:
                return float(self.list_cost_por_llamada.pop(0))
            return float(self.default_list_cost)

    def _usage_opencode(self, costo: float, entrada: int, salida: int) -> dict[str, Any]:
        return {
            "billing_source": self.billing_source,
            "list_cost": costo,
            "allowance": round(costo * 1.2, 12),
            "tokens": {
                "input": entrada,
                "output": salida,
                "reasoning": 0,
                "cache_read": 0,
                "cache_write_5m": 0,
                "cache_write_1h": 0,
            },
        }

    def _atender(self, handler: BaseHTTPRequestHandler, raw: bytes) -> None:
        ruta = handler.path.split("?", 1)[0]
        content_type = handler.headers.get("Content-Type") or ""
        cuerpo: Any = None
        if raw and "json" in content_type:
            try:
                cuerpo = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                cuerpo = None
        with self._lock:
            self.requests.append(
                {
                    "path": ruta,
                    "headers": {k.lower(): v for k, v in handler.headers.items()},
                    "body": raw.decode("utf-8", errors="replace"),
                    "json": cuerpo,
                }
            )
        if ruta == "/v1/chat/completions" and isinstance(cuerpo, Mapping):
            if cuerpo.get("stream"):
                self._chat_stream(handler, cuerpo)
            else:
                self._chat_json(handler, cuerpo)
            return
        if ruta == "/v1/embeddings" and isinstance(cuerpo, Mapping):
            self._embeddings(handler, cuerpo)
            return
        if ruta == "/v1/responses" and isinstance(cuerpo, Mapping):
            self._responses(handler, cuerpo)
            return
        self._json(
            handler,
            404,
            {"error": {"message": f"ruta desconocida: {ruta}", "type": "invalid_request_error"}},
        )

    def _json(
        self,
        handler: BaseHTTPRequestHandler,
        status: int,
        payload: Mapping[str, Any],
        content_type: str = "application/json",
    ) -> None:
        datos = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        handler.send_response(status)
        handler.send_header("Content-Type", content_type)
        handler.send_header("Content-Length", str(len(datos)))
        handler.end_headers()
        handler.wfile.write(datos)
        handler.wfile.flush()

    def _sse(self, handler: BaseHTTPRequestHandler, data: Mapping[str, Any] | str) -> None:
        if isinstance(data, str):
            linea = f"data: {data}\n\n"
        else:
            linea = f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
        handler.wfile.write(linea.encode("utf-8"))
        handler.wfile.flush()

    def _chat_stream(self, handler: BaseHTTPRequestHandler, cuerpo: Mapping[str, Any]) -> None:
        modelo = str(cuerpo.get("model") or "deepseek-v4.1-flash")
        costo = self._siguiente_costo()
        handler.send_response(200)
        handler.send_header("Content-Type", "text/event-stream")
        handler.end_headers()
        self._sse(
            handler,
            {
                "id": "chatcmpl-sim",
                "object": "chat.completion.chunk",
                "created": 0,
                "model": modelo,
                "choices": [
                    {
                        "index": 0,
                        "delta": {"role": "assistant", "content": self.chat_stream_texto},
                        "finish_reason": None,
                    }
                ],
            },
        )
        self._sse(
            handler,
            {
                "id": "chatcmpl-sim",
                "object": "chat.completion.chunk",
                "created": 0,
                "model": modelo,
                "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
            },
        )
        self._sse(
            handler,
            {
                "id": "chatcmpl-sim",
                "object": "chat.completion.chunk",
                "created": 0,
                "model": modelo,
                "choices": [],
                "usage": {
                    "prompt_tokens": 37,
                    "completion_tokens": 8,
                    "total_tokens": 45,
                    "opencode": self._usage_opencode(costo, 37, 8),
                },
            },
        )
        self._sse(handler, "[DONE]")

    def _chat_json(self, handler: BaseHTTPRequestHandler, cuerpo: Mapping[str, Any]) -> None:
        modelo = str(cuerpo.get("model") or "deepseek-v4.1-flash")
        costo = self._siguiente_costo()
        self._json(
            handler,
            200,
            {
                "id": "chatcmpl-sim",
                "object": "chat.completion",
                "created": 0,
                "model": modelo,
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": self.chat_json_texto},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": 50,
                    "completion_tokens": 10,
                    "total_tokens": 60,
                    "opencode": self._usage_opencode(costo, 50, 10),
                },
            },
        )

    def _embeddings(self, handler: BaseHTTPRequestHandler, cuerpo: Mapping[str, Any]) -> None:
        entrada = cuerpo.get("input", [])
        textos = [entrada] if isinstance(entrada, str) else list(entrada or [])
        dimensiones = cuerpo.get("dimensions")
        if not isinstance(dimensiones, int) or dimensiones <= 0:
            dimensiones = 1536
        costo = self._siguiente_costo()
        datos = [
            {
                "object": "embedding",
                "index": indice,
                "embedding": [0.01] * dimensiones,
            }
            for indice in range(len(textos))
        ]
        self._json(
            handler,
            200,
            {
                "object": "list",
                "model": str(cuerpo.get("model") or "text-embedding-3-small"),
                "data": datos,
                "usage": {
                    "prompt_tokens": max(1, 2 * len(textos)),
                    "total_tokens": max(1, 2 * len(textos)),
                    "opencode": self._usage_opencode(costo, max(1, 2 * len(textos)), 0),
                },
            },
        )

    def _responses(self, handler: BaseHTTPRequestHandler, cuerpo: Mapping[str, Any]) -> None:
        modelo = str(cuerpo.get("model") or "deepseek-v4.1-flash")
        costo = self._siguiente_costo()
        self._json(
            handler,
            200,
            {
                "id": "resp_sim",
                "object": "response",
                "created_at": 0,
                "model": modelo,
                "status": "completed",
                "parallel_tool_calls": True,
                "tool_choice": "auto",
                "tools": cuerpo.get("tools", []),
                "top_p": 1.0,
                "temperature": 1.0,
                "output": [
                    {
                        "id": "msg_sim",
                        "type": "message",
                        "role": "assistant",
                        "status": "completed",
                        "content": [
                            {
                                "type": "output_text",
                                "text": self.responses_texto,
                                "annotations": [
                                    {
                                        "type": "url_citation",
                                        "url": "https://example.com/fuente",
                                        "title": "Fuente",
                                        "start_index": 0,
                                        "end_index": 0,
                                    }
                                ],
                            }
                        ],
                    }
                ],
                "usage": {
                    "input_tokens": 20,
                    "output_tokens": 5,
                    "total_tokens": 25,
                    "opencode": self._usage_opencode(costo, 20, 5),
                },
            },
        )
