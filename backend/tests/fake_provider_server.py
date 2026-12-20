"""Servidor independiente del Proveedor falso para las pruebas E2E y demostraciones locales.

Uso: python -m tests.fake_provider_server  (escucha en 127.0.0.1:8787 por defecto)
"""

import os
import time
from http.server import BaseHTTPRequestHandler

from tests.fake_provider import FakeProvider


class E2EProvider(FakeProvider):
    """Proveedor falso con transcripción por defecto cuando no hay guion encolado."""

    def _transcripcion(self, handler: BaseHTTPRequestHandler) -> None:
        with self._lock:
            texto = self.transcriptions.pop(0) if self.transcriptions else "hola vox"
        self._send_json(handler, 200, {"text": texto})


def main() -> None:
    puerto = int(os.environ.get("FAKE_PROVIDER_PORT", "8787"))
    proveedor = E2EProvider(port=puerto)
    print(f"Proveedor falso escuchando en {proveedor.base_url}", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        proveedor.close()


if __name__ == "__main__":
    main()
