"""Stub HTTP local de Open-Meteo (geocodificación + previsión actual) para pruebas."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

CIUDADES_POR_DEFECTO: dict[str, dict[str, Any]] = {
    "madrid": {
        "name": "Madrid",
        "country": "España",
        "admin1": "Comunidad de Madrid",
        "latitude": 40.4168,
        "longitude": -3.7038,
        "timezone": "Europe/Madrid",
    },
    "london": {
        "name": "London",
        "country": "United Kingdom",
        "admin1": "England",
        "latitude": 51.5074,
        "longitude": -0.1278,
        "timezone": "Europe/London",
    },
    "londres": {
        "name": "Londres",
        "country": "Reino Unido",
        "admin1": "Inglaterra",
        "latitude": 51.5074,
        "longitude": -0.1278,
        "timezone": "Europe/London",
    },
}


class FakeOpenMeteo:
    """Imita los endpoints de geocodificación y previsión actual de Open-Meteo."""

    def __init__(self, port: int = 0) -> None:
        self.mode = "ok"  # ok | not_found | error | invalid
        self.temperature = 14.5
        self.apparent_temperature = 13.2
        self.wind_speed = 8.4
        self.weather_code = 2
        self.requests: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def do_GET(self) -> None:
                fake._handle(self)

        self._server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def base_url(self) -> str:
        address = self._server.server_address
        host = address[0]
        port = address[1]
        if not isinstance(host, str):
            raise TypeError("El stub de Open-Meteo debe escuchar en una dirección de texto")
        return f"http://{host}:{port}"

    @property
    def geocoding_url(self) -> str:
        return f"{self.base_url}/v1/search"

    @property
    def forecast_url(self) -> str:
        return f"{self.base_url}/v1/forecast"

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=2)

    def _send_json(
        self, handler: BaseHTTPRequestHandler, status: int, payload: dict[str, Any]
    ) -> None:
        data = json.dumps(payload).encode("utf-8")
        handler.send_response(status)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data)

    def _handle(self, handler: BaseHTTPRequestHandler) -> None:
        partes = urlsplit(handler.path)
        parametros = {clave: valores[0] for clave, valores in parse_qs(partes.query).items()}
        with self._lock:
            self.requests.append({"path": partes.path, "query": parametros})
        if self.mode == "error":
            self._send_json(handler, 500, {"error": True, "reason": "Internal error"})
            return
        if partes.path == "/v1/search":
            if self.mode == "not_found":
                self._send_json(handler, 200, {"results": []})
                return
            nombre = str(parametros.get("name", "")).strip().lower()
            ciudad = CIUDADES_POR_DEFECTO.get(nombre)
            if ciudad is None:
                self._send_json(handler, 200, {"generationtime_ms": 0.1})
                return
            self._send_json(handler, 200, {"results": [ciudad]})
            return
        if partes.path == "/v1/forecast":
            if self.mode == "invalid":
                self._send_json(handler, 200, {"latitude": 0, "longitude": 0})
                return
            self._send_json(
                handler,
                200,
                {
                    "latitude": float(parametros.get("latitude", 0)),
                    "longitude": float(parametros.get("longitude", 0)),
                    "timezone": "Europe/Madrid",
                    "current": {
                        "time": "2026-12-20T10:00",
                        "interval": 900,
                        "temperature_2m": self.temperature,
                        "apparent_temperature": self.apparent_temperature,
                        "weather_code": self.weather_code,
                        "wind_speed_10m": self.wind_speed,
                    },
                    "current_units": {
                        "temperature_2m": "°C",
                        "apparent_temperature": "°C",
                        "weather_code": "wmo code",
                        "wind_speed_10m": "km/h",
                    },
                },
            )
            return
        self._send_json(handler, 404, {"error": True, "reason": "Not found"})
