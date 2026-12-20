"""Proveedor falso: servidor HTTP local compatible con OpenAI para pruebas de la costura 1."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class FakeProvider:
    """Imita los endpoints de OpenAI que usa Vox y registra cada petición recibida."""

    def __init__(self) -> None:
        self.mode = "ok"
        self.delay_seconds = 0.0
        self.requests: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length else b""
                with fake._lock:
                    fake.requests.append(
                        {
                            "method": "POST",
                            "path": self.path,
                            "headers": {key.lower(): value for key, value in self.headers.items()},
                            "body": raw.decode("utf-8"),
                        }
                    )
                fake._handle(self)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def base_url(self) -> str:
        address = self._server.server_address
        host = address[0]
        port = address[1]
        if not isinstance(host, str):
            raise TypeError("El Proveedor falso debe escuchar en una dirección de texto")
        return f"http://{host}:{port}/v1"

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=2)

    def _send(self, handler: BaseHTTPRequestHandler, status: int, payload: dict[str, Any]) -> None:
        data = json.dumps(payload).encode("utf-8")
        handler.send_response(status)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data)

    def _handle(self, handler: BaseHTTPRequestHandler) -> None:
        if self.delay_seconds > 0:
            time.sleep(self.delay_seconds)
        mode = self.mode
        if mode == "ok":
            self._send(
                handler,
                200,
                {
                    "id": "chatcmpl-fake",
                    "object": "chat.completion",
                    "created": 0,
                    "model": "fake-model",
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": "ok"},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                },
            )
            return
        if mode == "insufficient_quota":
            self._send(
                handler,
                429,
                {
                    "error": {
                        "message": "You exceeded your current quota",
                        "type": "insufficient_quota",
                        "code": "insufficient_quota",
                    }
                },
            )
            return
        status_by_mode = {"401": 401, "402": 402, "403": 403, "429": 429, "500": 500}
        status = status_by_mode.get(mode, 500)
        error_type = "invalid_request_error" if status < 500 else "server_error"
        self._send(
            handler,
            status,
            {"error": {"message": f"fallo simulado ({mode})", "type": error_type, "code": mode}},
        )
