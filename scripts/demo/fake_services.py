"""Servicios falsos locales para grabar la demo reproducible de Vox sin credenciales.

Levanta en 127.0.0.1:
- Proveedor falso compatible con OpenAI en 8787 (con TTS de 2 s para poder mostrar la Interrupción).
- Stub de Open-Meteo en 8788 (geocodificación + previsión actual).

Uso (desde la raíz del repositorio):
    PYTHONPATH=backend backend/.venv/Scripts/python.exe scripts/demo/fake_services.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ / "backend") not in sys.path:
    sys.path.insert(0, str(RAIZ / "backend"))

from tests.fake_open_meteo import FakeOpenMeteo  # noqa: E402
from tests.fake_provider import _wav_de_prueba  # noqa: E402
from tests.fake_provider_server import E2EProvider  # noqa: E402


def main() -> None:
    proveedor = E2EProvider(port=8787)
    # Un TTS de 2 s permite ver el estado «Hablando» y una Interrupción real en la grabación.
    proveedor.speech_wav = _wav_de_prueba(frecuencia=440.0, duracion=2.0, tasa=16000)
    open_meteo = FakeOpenMeteo(port=8788)
    print(f"Proveedor falso: {proveedor.base_url}", flush=True)
    print(f"Open-Meteo falso: {open_meteo.base_url}", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        proveedor.close()
        open_meteo.close()


if __name__ == "__main__":
    main()
