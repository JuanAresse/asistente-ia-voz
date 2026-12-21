"""Proveedor falso: servidor HTTP local compatible con OpenAI para pruebas de la costura 1."""

import hashlib
import io
import json
import math
import re
import struct
import threading
import time
import wave
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


def _wav_de_prueba(frecuencia: float = 440.0, duracion: float = 0.15, tasa: int = 16000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as salida:
        salida.setnchannels(1)
        salida.setsampwidth(2)
        salida.setframerate(tasa)
        cuadros = b"".join(
            struct.pack("<h", int(6000 * math.sin(2 * math.pi * frecuencia * i / tasa)))
            for i in range(int(tasa * duracion))
        )
        salida.writeframes(cuadros)
    return buffer.getvalue()


@dataclass(frozen=True)
class UsoFake:
    """Uso determinista que el Proveedor falso reporta en chat.

    Por defecto: 11 tokens de entrada, 7 de salida y 18 en total. El total se puede fijar
    a mano con `total_tokens`; `FakeProvider.usage = None` simula un Proveedor que no
    reporta uso (ni en chat ni en embeddings).
    """

    entrada_tokens: int = 11
    salida_tokens: int = 7
    total_tokens: int | None = None

    def como_openai(self) -> dict[str, int]:
        total = (
            self.entrada_tokens + self.salida_tokens
            if self.total_tokens is None
            else self.total_tokens
        )
        return {
            "prompt_tokens": self.entrada_tokens,
            "completion_tokens": self.salida_tokens,
            "total_tokens": total,
        }


@dataclass
class ChatReply:
    """Respuesta guionizada del chat: texto, retraso entre fragmentos y llamadas a herramientas.

    Cada llamada de `tool_calls` es `{"name": "...", "arguments": {...} | "json", "id": "..."}`
    (`id` es opcional). Si hay `tool_calls`, pasa `texto=""` salvo que quieras un preámbulo.
    """

    texto: str = "Hola, soy Vox."
    retraso: float = 0.0
    piezas: list[str] | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)

    def fragmentos(self) -> list[str]:
        if self.piezas is not None:
            return self.piezas
        if self.retraso <= 0:
            return [self.texto] if self.texto else []
        return re.findall(r"\S+\s*", self.texto)


@dataclass
class ResponsesReply:
    """Respuesta guionizada de la Responses API con texto y fuentes citadas."""

    texto: str = "Resultado de búsqueda web falso."
    fuentes: list[dict[str, str]] = field(default_factory=list)


ERRORES_POR_MODO: dict[str, tuple[int, dict[str, Any]]] = {
    "401": (
        401,
        {
            "error": {
                "message": "Incorrect API key provided",
                "type": "invalid_request_error",
                "code": "invalid_api_key",
            }
        },
    ),
    "402": (
        402,
        {
            "error": {
                "message": "Insufficient balance",
                "type": "invalid_request_error",
                "code": "insufficient_balance",
            }
        },
    ),
    "403": (
        403,
        {
            "error": {
                "message": "Forbidden",
                "type": "invalid_request_error",
                "code": "forbidden",
            }
        },
    ),
    "429": (
        429,
        {
            "error": {
                "message": "Rate limit reached",
                "type": "rate_limit_error",
                "code": "rate_limit_exceeded",
            }
        },
    ),
    "insufficient_quota": (
        429,
        {
            "error": {
                "message": "You exceeded your current quota",
                "type": "insufficient_quota",
                "code": "insufficient_quota",
            }
        },
    ),
    "500": (
        500,
        {"error": {"message": "Internal error", "type": "server_error", "code": "server_error"}},
    ),
}


class FakeProvider:
    """Imita los endpoints de OpenAI que usa Vox y registra cada petición recibida.

    Uso determinista: `usage` (por defecto `UsoFake(11, 7)` → 11/7/18) se emite como chunk
    final con `choices: []` en chat streaming solo si la petición trae
    `stream_options.include_usage`, y en las respuestas no streaming de chat. Embeddings
    reporta `prompt_tokens` y `total_tokens` iguales al número de entradas. `usage = None`
    omite el uso en chat y embeddings; STT no reporta uso salvo `transcription_usage`.
    """

    def __init__(self, port: int = 0, host: str = "127.0.0.1") -> None:
        self.mode = "ok"
        self.mode_por_ruta: dict[str, str] = {}
        self.delay_seconds = 0.0
        self.usage: UsoFake | None = UsoFake()
        self.transcription_usage: dict[str, int] | None = None
        self.requests: list[dict[str, Any]] = []
        self.transcriptions: list[str] = []
        self.chat_replies: list[ChatReply] = []
        self.responses_replies: list[ResponsesReply] = []
        self.responses_mode: str | None = None
        self.responses_delay_seconds = 0.0
        self.web_search_replies: list[list[dict[str, Any]]] = []
        self.web_search_delay_seconds = 0.0
        self.completion_replies: list[str] = []
        self.extraction_replies: list[Any] = []
        self.extraction_mode: str | None = None
        self.embedding_replies: list[list[float]] = []
        self.embedding_map: dict[str, list[float]] = {}
        self.fail_embeddings = False
        self.speech_wav = _wav_de_prueba()
        self.speech_delay_seconds = 0.0
        self._lock = threading.Lock()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length else b""
                fake._handle(self, raw)

        self._server = ThreadingHTTPServer((host, port), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def origin(self) -> str:
        address = self._server.server_address
        host = address[0]
        port = address[1]
        if not isinstance(host, str):
            raise TypeError("El Proveedor falso debe escuchar en una dirección de texto")
        return f"http://{host}:{port}"

    @property
    def base_url(self) -> str:
        return f"{self.origin}/v1"

    @property
    def web_search_url(self) -> str:
        return f"{self.origin}/console/api/websearch"

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=2)

    def peticiones(self, ruta: str) -> list[dict[str, Any]]:
        with self._lock:
            return [peticion for peticion in self.requests if peticion["path"] == ruta]

    def _send_json(
        self,
        handler: BaseHTTPRequestHandler,
        status: int,
        payload: dict[str, Any],
        headers: dict[str, str] | None = None,
    ) -> None:
        data = json.dumps(payload).encode("utf-8")
        try:
            handler.send_response(status)
            for nombre, valor in (headers or {}).items():
                handler.send_header(nombre, valor)
            handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(len(data)))
            handler.end_headers()
            handler.wfile.write(data)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            return

    def _send_bytes(
        self, handler: BaseHTTPRequestHandler, status: int, data: bytes, content_type: str
    ) -> None:
        try:
            handler.send_response(status)
            handler.send_header("Content-Type", content_type)
            handler.send_header("Content-Length", str(len(data)))
            handler.end_headers()
            handler.wfile.write(data)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            return

    def _handle(self, handler: BaseHTTPRequestHandler, raw: bytes) -> None:
        ruta = handler.path.split("?", 1)[0]
        if raw == b"" and ruta.startswith("/v1/"):
            return
        content_type = handler.headers.get("Content-Type") or ""
        cuerpo_json: Any = None
        if raw and "json" in content_type:
            try:
                cuerpo_json = json.loads(raw)
            except json.JSONDecodeError:
                cuerpo_json = None
        with self._lock:
            self.requests.append(
                {
                    "method": "POST",
                    "path": ruta,
                    "headers": {key.lower(): value for key, value in handler.headers.items()},
                    "body": raw.decode("utf-8", errors="replace"),
                    "json": cuerpo_json,
                }
            )
        if self.delay_seconds > 0:
            time.sleep(self.delay_seconds)
        modo = self.mode_por_ruta.get(ruta, self.mode)
        if modo in ERRORES_POR_MODO:
            status, payload = ERRORES_POR_MODO[modo]
            headers = {"Retry-After": "7"} if status == 429 else None
            self._send_json(handler, status, payload, headers=headers)
            return
        if ruta == "/v1/chat/completions":
            self._chat(handler, cuerpo_json if isinstance(cuerpo_json, dict) else {})
            return
        if ruta == "/v1/responses":
            self._responses(handler, cuerpo_json if isinstance(cuerpo_json, dict) else {})
            return
        if ruta == "/v1/audio/transcriptions":
            self._transcripcion(handler)
            return
        if ruta == "/v1/audio/speech":
            self._speech(handler)
            return
        if ruta == "/v1/embeddings":
            self._embeddings(handler, cuerpo_json if isinstance(cuerpo_json, dict) else {})
            return
        if ruta == "/console/api/websearch":
            self._web_search(handler)
            return
        self._send_json(
            handler,
            404,
            {"error": {"message": f"ruta desconocida: {ruta}", "type": "invalid_request_error"}},
        )

    def _tomar_extraccion(self) -> str:
        if self.extraction_replies:
            elemento = self.extraction_replies.pop(0)
            if isinstance(elemento, str):
                return elemento
            return json.dumps(elemento, ensure_ascii=False)
        if self.completion_replies:
            primero = self.completion_replies[0]
            try:
                datos = json.loads(primero)
            except (TypeError, json.JSONDecodeError):
                datos = None
            if isinstance(datos, dict) and set(datos).intersection(
                {
                    "operaciones",
                    "recuerdos",
                    "memorias",
                    "altas",
                    "actualizaciones",
                    "bajas",
                    "cambios",
                }
            ):
                return self.completion_replies.pop(0)
        return json.dumps({"operaciones": []})

    def _chat(self, handler: BaseHTTPRequestHandler, body: dict[str, Any]) -> None:
        if not body.get("stream"):
            estructurado = body.get("response_format") is not None
            modo_extraccion = self.extraction_mode or self.mode_por_ruta.get(
                "/v1/chat/completions/extraction"
            )
            if estructurado and modo_extraccion in ERRORES_POR_MODO:
                status, payload_error = ERRORES_POR_MODO[modo_extraccion]
                headers = {"Retry-After": "7"} if status == 429 else None
                self._send_json(handler, status, payload_error, headers=headers)
                return
            with self._lock:
                if estructurado:
                    texto = self._tomar_extraccion()
                else:
                    texto = self.completion_replies.pop(0) if self.completion_replies else "ok"
            payload: dict[str, Any] = {
                "id": "chatcmpl-fake",
                "object": "chat.completion",
                "created": 0,
                "model": "fake-model",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": texto},
                        "finish_reason": "stop",
                    }
                ],
            }
            if self.usage is not None:
                payload["usage"] = self.usage.como_openai()
            self._send_json(handler, 200, payload)
            return
        with self._lock:
            reply = self.chat_replies.pop(0) if self.chat_replies else ChatReply()
        handler.send_response(200)
        handler.send_header("Content-Type", "text/event-stream")
        handler.end_headers()
        primero = True
        for fragmento in reply.fragmentos():
            if reply.retraso > 0:
                time.sleep(reply.retraso)
            delta: dict[str, Any] = {"content": fragmento}
            if primero:
                delta["role"] = "assistant"
                primero = False
            self._chunk(handler, delta, None)
        for indice, llamada in enumerate(reply.tool_calls):
            id_llamada = str(llamada.get("id") or f"call_{indice + 1}")
            nombre = str(llamada.get("name") or "")
            argumentos = llamada.get("arguments", {})
            texto_args = (
                argumentos
                if isinstance(argumentos, str)
                else json.dumps(argumentos, ensure_ascii=False)
            )
            corte = len(texto_args) // 2
            delta_llamada: dict[str, Any] = {
                "tool_calls": [
                    {
                        "index": indice,
                        "id": id_llamada,
                        "type": "function",
                        "function": {"name": nombre, "arguments": texto_args[:corte]},
                    }
                ]
            }
            if primero:
                delta_llamada["role"] = "assistant"
                primero = False
            self._chunk(handler, delta_llamada, None)
            if corte < len(texto_args):
                self._chunk(
                    handler,
                    {
                        "tool_calls": [
                            {
                                "index": indice,
                                "function": {"arguments": texto_args[corte:]},
                            }
                        ]
                    },
                    None,
                )
        finish_reason = "tool_calls" if reply.tool_calls else "stop"
        self._chunk(handler, {}, finish_reason)
        stream_options = body.get("stream_options")
        incluir_uso = isinstance(stream_options, dict) and bool(stream_options.get("include_usage"))
        if incluir_uso and self.usage is not None:
            self._chunk_uso(handler, self.usage.como_openai())
        try:
            handler.wfile.write(b"data: [DONE]\n\n")
            handler.wfile.flush()
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            return

    def _chunk(
        self, handler: BaseHTTPRequestHandler, delta: dict[str, Any], finish_reason: str | None
    ) -> None:
        data = {
            "id": "chatcmpl-fake",
            "object": "chat.completion.chunk",
            "created": 0,
            "model": "fake-model",
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
        }
        self._escribir_sse(handler, data)

    def _chunk_uso(self, handler: BaseHTTPRequestHandler, usage: dict[str, int]) -> None:
        data = {
            "id": "chatcmpl-fake",
            "object": "chat.completion.chunk",
            "created": 0,
            "model": "fake-model",
            "choices": [],
            "usage": usage,
        }
        self._escribir_sse(handler, data)

    @staticmethod
    def _escribir_sse(handler: BaseHTTPRequestHandler, data: dict[str, Any]) -> None:
        try:
            handler.wfile.write(f"data: {json.dumps(data)}\n\n".encode())
            handler.wfile.flush()
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            return

    def _responses(self, handler: BaseHTTPRequestHandler, body: dict[str, Any]) -> None:
        modo = self.responses_mode
        if modo is not None and modo in ERRORES_POR_MODO:
            status, payload = ERRORES_POR_MODO[modo]
            self._send_json(handler, status, payload)
            return
        if self.responses_delay_seconds > 0:
            time.sleep(self.responses_delay_seconds)
        with self._lock:
            reply = self.responses_replies.pop(0) if self.responses_replies else ResponsesReply()
        entrada = body.get("input")
        if isinstance(entrada, str):
            consulta = entrada
        else:
            consulta = json.dumps(entrada, ensure_ascii=False)[:200]
        anotaciones: list[dict[str, Any]] = []
        for fuente in reply.fuentes:
            url = str(fuente.get("url") or "").strip()
            if not url:
                continue
            anotaciones.append(
                {
                    "type": "url_citation",
                    "url": url,
                    "title": str(fuente.get("titulo") or url),
                    "start_index": 0,
                    "end_index": 0,
                }
            )
        payload = {
            "id": "resp_fake",
            "object": "response",
            "created_at": 0,
            "model": str(body.get("model") or "fake-model"),
            "status": "completed",
            "parallel_tool_calls": True,
            "tool_choice": "auto",
            "tools": body.get("tools", []),
            "top_p": 1.0,
            "temperature": 1.0,
            "output": [
                {
                    "id": "ws_fake",
                    "type": "web_search_call",
                    "status": "completed",
                    "action": {"type": "search", "query": consulta},
                },
                {
                    "id": "msg_fake",
                    "type": "message",
                    "role": "assistant",
                    "status": "completed",
                    "content": [
                        {
                            "type": "output_text",
                            "text": reply.texto,
                            "annotations": anotaciones,
                        }
                    ],
                },
            ],
        }
        self._send_json(handler, 200, payload)

    def _web_search(self, handler: BaseHTTPRequestHandler) -> None:
        if self.web_search_delay_seconds > 0:
            time.sleep(self.web_search_delay_seconds)
        with self._lock:
            resultados = self.web_search_replies.pop(0) if self.web_search_replies else []
        self._send_json(handler, 200, {"providerID": "opencode", "results": resultados})

    def _transcripcion(self, handler: BaseHTTPRequestHandler) -> None:
        with self._lock:
            texto = self.transcriptions.pop(0) if self.transcriptions else ""
        payload: dict[str, Any] = {"text": texto}
        if self.transcription_usage is not None:
            payload["usage"] = dict(self.transcription_usage)
        self._send_json(handler, 200, payload)

    def _speech(self, handler: BaseHTTPRequestHandler) -> None:
        if self.speech_delay_seconds > 0:
            time.sleep(self.speech_delay_seconds)
        self._send_bytes(handler, 200, self.speech_wav, "audio/wav")

    @staticmethod
    def _vector_determinista(texto: str, dimensiones: int) -> list[float]:
        valores: list[float] = []
        bloque = 0
        while len(valores) < dimensiones:
            digest = hashlib.sha256(f"{texto}:{bloque}".encode()).digest()
            for inicio in range(0, len(digest), 4):
                if len(valores) >= dimensiones:
                    break
                entero = int.from_bytes(digest[inicio : inicio + 4], "big")
                valores.append((entero / 0xFFFFFFFF) * 2.0 - 1.0)
            bloque += 1
        norma = math.sqrt(math.fsum(valor * valor for valor in valores)) or 1.0
        return [valor / norma for valor in valores]

    @staticmethod
    def _ajustar_dimension(vector: list[float], dimensiones: int) -> list[float]:
        ajustado = [float(valor) for valor in vector[:dimensiones]]
        if len(ajustado) < dimensiones:
            ajustado.extend([0.0] * (dimensiones - len(ajustado)))
        return ajustado

    def _embeddings(self, handler: BaseHTTPRequestHandler, body: dict[str, Any]) -> None:
        if self.fail_embeddings:
            self._send_json(
                handler,
                500,
                {"error": {"message": "Embeddings failure", "type": "server_error"}},
            )
            return
        entrada = body.get("input", [])
        if isinstance(entrada, str):
            textos = [entrada]
        elif isinstance(entrada, list):
            textos = [str(texto) for texto in entrada]
        else:
            self._send_json(handler, 400, {"error": {"message": "input no válido"}})
            return
        dimensiones = body.get("dimensions")
        if not isinstance(dimensiones, int) or dimensiones <= 0:
            dimensiones = 1536
        datos: list[dict[str, Any]] = []
        with self._lock:
            for indice, texto in enumerate(textos):
                if self.embedding_replies:
                    vector = self.embedding_replies.pop(0)
                elif texto in self.embedding_map:
                    vector = self.embedding_map[texto]
                else:
                    vector = self._vector_determinista(texto, dimensiones)
                datos.append(
                    {
                        "object": "embedding",
                        "index": indice,
                        "embedding": self._ajustar_dimension(vector, dimensiones),
                    }
                )
        payload: dict[str, Any] = {
            "object": "list",
            "data": datos,
            "model": str(body.get("model") or "fake-embeddings"),
        }
        if self.usage is not None:
            payload["usage"] = {"prompt_tokens": len(textos), "total_tokens": len(textos)}
        self._send_json(handler, 200, payload)
