"""Genera la traza OTel de ejemplo sanitizada y su captura PNG.

Ejecuta un Turno real de Vox con el Proveedor falso (sin red externa ni Clave real)
contra PostgreSQL: recupera un Recuerdo, ejecuta las Herramientas `recuerdo` y
`hora_fecha`, responde con TTS y lanza la extracción de Recuerdos en segundo plano.
Con un `TracerProvider` en memoria + exportador OTLP JSON sanitizado escribe:

- `docs/observabilidad/traza-ejemplo.json` (OTLP JSON sin contenido ni Clave)
- `docs/observabilidad/traza-ejemplo.png` (árbol/línea de tiempo renderizado desde
  ese JSON con Playwright/Chromium headless; sin servicios externos)

Uso desde `backend/` (PowerShell):

    $env:PYTHONPATH = (Get-Location).Path
    $env:DATABASE_URL = "postgresql+asyncpg://vox:vox@localhost:5433/vox"
    python -m evals.traza_ejemplo

La captura requiere Node 22 y Playwright con Chromium (dependencias de `frontend/`;
si `frontend/node_modules` no existe, se puede apuntar `NODE_PATH` a un
`node_modules` con Playwright). Los artefactos por defecto se escriben en la raíz
del repositorio.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from evals.otlp_json import otlp_json_de_spans
from tests.fake_provider import ChatReply, FakeProvider

if TYPE_CHECKING:
    from opentelemetry.sdk.trace import ReadableSpan, TracerProvider

RAIZ = Path(__file__).resolve().parents[2]
DIR_SALIDA = RAIZ / "docs" / "observabilidad"
JSON_POR_DEFECTO = DIR_SALIDA / "traza-ejemplo.json"
PNG_POR_DEFECTO = DIR_SALIDA / "traza-ejemplo.png"
RENDERIZADOR = RAIZ / "frontend" / "scripts" / "renderizar-traza.cjs"
DATABASE_URL_POR_DEFECTO = "postgresql+asyncpg://vox:vox@localhost:5433/vox"

# Datos ficticios de ejemplo: nunca deben aparecer en la traza exportada.
CLAVE_FICTICIA = "sk-traza-ejemplo-ficticia"
TEXTO_USUARIO_SEMILLA = "me gusta el café"
TEXTO_ASISTENTE_SEMILLA = "Lo recordaré."
RECUERDO_SEMILLA = "Al Usuario le gusta el café"
TEXTO_USUARIO_EJEMPLO = "¿Qué hora es? Recuerda que me gusta el té verde"
TEXTO_ASISTENTE_EJEMPLO = "Son las doce. Anoté que te gusta el té verde."
RECUERDO_HERRAMIENTA = "Al Usuario le gusta el té verde"
RECUERDO_EXTRACCION = "El Usuario se llama Ana"
AUDIO_EJEMPLO = b"audio-ficticio-de-ejemplo-sin-voz-real"


def config_proveedor() -> dict[str, Any]:
    """Configuración BYOK de ejemplo contra el Proveedor falso local."""
    return {
        "preset": "openai",
        "base_url": None,
        "clave": CLAVE_FICTICIA,
        "modelos": {
            "chat": "gpt-4o-mini",
            "stt": "gpt-4o-mini-transcribe",
            "tts": "gpt-4o-mini-tts",
            "embeddings": "text-embedding-3-small",
        },
        "voces": {"es": "nova", "en": "alloy"},
        "usar_busqueda_web_nativa": True,
        "capacidades_declaradas": {"stt": False, "tts": False, "embeddings": False},
    }


def _esperar(condicion: Callable[[], bool], descripcion: str, timeout: float = 10.0) -> None:
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        if condicion():
            return
        time.sleep(0.02)
    raise TimeoutError(f"Tiempo agotado esperando: {descripcion}")


def _recibir_hasta(ws: Any, tipo_final: str) -> list[dict[str, Any]]:
    eventos: list[dict[str, Any]] = []
    while True:
        evento: dict[str, Any] = ws.receive_json()
        eventos.append(evento)
        if evento["type"] == tipo_final:
            return eventos


def _enviar_turno(ws: Any) -> list[dict[str, Any]]:
    ws.send_json({"type": "utterance", "mime": "audio/wav", "modo": "pulsar_para_hablar"})
    ws.send_bytes(AUDIO_EJEMPLO)
    eventos = _recibir_hasta(ws, "assistant.done")
    if eventos[-1].get("status") != "completado":
        raise RuntimeError(f"El Turno de ejemplo no se completó: {eventos[-1]}")
    return eventos


def _extraccion_con_altas(span: ReadableSpan) -> bool:
    if span.name != "vox.memory.extract":
        return False
    altas = (span.attributes or {}).get("vox.memory.altas")
    return isinstance(altas, int) and altas >= 1


def _memorias(client: TestClient, perfil_id: str) -> list[dict[str, Any]]:
    respuesta = client.get("/api/memories", headers={"X-Vox-Profile": perfil_id})
    respuesta.raise_for_status()
    datos: list[dict[str, Any]] = respuesta.json()
    return datos


def _entorno_node() -> dict[str, str]:
    entorno = os.environ.copy()
    candidatos = [RAIZ / "frontend" / "node_modules"]
    existente = entorno.get("NODE_PATH")
    if existente:
        candidatos.extend(Path(parte) for parte in existente.split(os.pathsep) if parte)
    presentes = [str(ruta) for ruta in candidatos if ruta.exists()]
    if presentes:
        entorno["NODE_PATH"] = os.pathsep.join(dict.fromkeys(presentes))
    return entorno


def renderizar_png(json_path: Path, png_path: Path) -> None:
    """Renderiza el árbol/línea de tiempo del JSON OTLP a PNG con Playwright/Chromium."""
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("No se encontró Node.js para renderizar la captura de la traza")
    if not RENDERIZADOR.exists():
        raise RuntimeError(f"No existe el renderizador: {RENDERIZADOR}")
    resultado = subprocess.run(
        [node, str(RENDERIZADOR), str(json_path), str(png_path)],
        cwd=RAIZ,
        env=_entorno_node(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )
    if resultado.returncode != 0:
        detalle = (resultado.stderr or resultado.stdout or "").strip()
        raise RuntimeError(f"Falló el renderizado PNG de la traza: {detalle[:600]}")
    if not png_path.exists() or png_path.stat().st_size == 0:
        raise RuntimeError("El renderizador no produjo el archivo PNG")


def generar_traza_ejemplo(
    *,
    database_url: str | None = None,
    json_path: Path | None = None,
    png_path: Path | None = None,
    renderizar: bool = True,
) -> dict[str, Any]:
    """Ejecuta el Turno de ejemplo y escribe el JSON OTLP saneado y la captura PNG."""
    try:
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import SimpleSpanProcessor
        from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    except ImportError as exc:
        raise RuntimeError(
            "La traza de ejemplo requiere el extra [otel]: "
            'instalalo con `pip install -e ".[dev,otel]"` en backend/'
        ) from exc
    url_basedatos = database_url or os.environ.get("DATABASE_URL") or DATABASE_URL_POR_DEFECTO
    ruta_json = json_path or JSON_POR_DEFECTO
    ruta_png = png_path or PNG_POR_DEFECTO
    fake = FakeProvider()
    exporter = InMemorySpanExporter()
    provider: TracerProvider | None = None
    spans: list[ReadableSpan] = []
    try:
        settings = Settings(
            database_url=url_basedatos,
            openai_base_url=fake.base_url,
            openai_api_key=None,
            provider_timeout_seconds=5.0,
            rate_limit_ws_connections=0,
            rate_limit_turns=0,
            log_level="WARNING",
        )
        provider = TracerProvider(
            resource=Resource.create(
                {
                    "service.name": settings.otel_service_name,
                    "service.version": settings.app_version,
                }
            )
        )
        provider.add_span_processor(SimpleSpanProcessor(exporter))
        application = create_app(settings, tracer_provider=provider)
        perfil_id = str(uuid.uuid4())
        with (
            TestClient(application) as client,
            client.websocket_connect("/ws/conversation") as ws,
        ):
            ws.send_json(
                {
                    "type": "session.init",
                    "perfil_id": perfil_id,
                    "idioma": "es",
                    "zona_horaria": "Europe/Madrid",
                    "conversacion_id": None,
                    "proveedor": config_proveedor(),
                }
            )
            listo = ws.receive_json()
            if listo.get("type") != "session.ready":
                raise RuntimeError(f"La sesión de ejemplo no arrancó: {listo}")

            # Turno previo: guarda un Recuerdo para que el Turno de ejemplo lo recupere.
            fake.transcriptions.append(TEXTO_USUARIO_SEMILLA)
            fake.chat_replies.append(ChatReply(texto=TEXTO_ASISTENTE_SEMILLA))
            fake.extraction_replies.append(
                {"operaciones": [{"accion": "guardar", "contenido": RECUERDO_SEMILLA}]}
            )
            _enviar_turno(ws)
            _esperar(
                lambda: any(
                    recuerdo["contenido"] == RECUERDO_SEMILLA
                    for recuerdo in _memorias(client, perfil_id)
                ),
                "Recuerdo semilla guardado",
            )
            _esperar(
                lambda: any(
                    span.name == "vox.memory.extract" for span in exporter.get_finished_spans()
                ),
                "extracción del Turno semilla finalizada",
            )
            exporter.clear()

            # Turno de ejemplo: recuperación + Herramientas + TTS + extracción en background.
            fake.transcriptions.append(TEXTO_USUARIO_EJEMPLO)
            fake.chat_replies.extend(
                [
                    ChatReply(
                        texto="",
                        tool_calls=[
                            {
                                "id": "call_recuerdo",
                                "name": "recuerdo",
                                "arguments": {
                                    "accion": "guardar",
                                    "contenido": RECUERDO_HERRAMIENTA,
                                },
                            },
                            {"id": "call_hora", "name": "hora_fecha", "arguments": {}},
                        ],
                    ),
                    ChatReply(texto=TEXTO_ASISTENTE_EJEMPLO),
                ]
            )
            fake.extraction_replies.append(
                {"operaciones": [{"accion": "guardar", "contenido": RECUERDO_EXTRACCION}]}
            )
            eventos = _enviar_turno(ws)
            turno_id = str(eventos[0]["turno_id"])
            conversacion_id = str(eventos[0]["conversacion_id"])
            _esperar(
                lambda: (
                    {RECUERDO_HERRAMIENTA, RECUERDO_EXTRACCION}
                    <= {recuerdo["contenido"] for recuerdo in _memorias(client, perfil_id)}
                ),
                "Recuerdos de Herramienta y extracción",
            )
            _esperar(
                lambda: any(_extraccion_con_altas(span) for span in exporter.get_finished_spans()),
                "span de extracción del Turno de ejemplo",
            )
            spans = list(exporter.get_finished_spans())

        documento = otlp_json_de_spans(spans)
        ruta_json.parent.mkdir(parents=True, exist_ok=True)
        ruta_json.write_text(
            json.dumps(documento, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        if renderizar:
            ruta_png.parent.mkdir(parents=True, exist_ok=True)
            renderizar_png(ruta_json, ruta_png)
        return {
            "turno_id": turno_id,
            "conversacion_id": conversacion_id,
            "spans": len(spans),
            "json": str(ruta_json),
            "json_bytes": ruta_json.stat().st_size,
            "png": str(ruta_png) if renderizar else None,
            "png_bytes": ruta_png.stat().st_size if renderizar and ruta_png.exists() else 0,
        }
    finally:
        fake.close()
        if provider is not None:
            provider.shutdown()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m evals.traza_ejemplo",
        description="Genera la traza OTel de ejemplo sanitizada (JSON OTLP + PNG).",
    )
    parser.add_argument("--database-url", default=None, help="URL de PostgreSQL migrada")
    parser.add_argument("--json", type=Path, default=JSON_POR_DEFECTO, help="Salida JSON OTLP")
    parser.add_argument("--png", type=Path, default=PNG_POR_DEFECTO, help="Salida PNG")
    parser.add_argument(
        "--sin-png",
        action="store_true",
        help="Solo escribir el JSON (no invocar Node/Playwright)",
    )
    args = parser.parse_args(argv)
    try:
        resumen = generar_traza_ejemplo(
            database_url=args.database_url,
            json_path=args.json,
            png_path=args.png,
            renderizar=not args.sin_png,
        )
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(
        f"Traza de ejemplo lista: {resumen['spans']} spans, "
        f"JSON {resumen['json_bytes']} bytes en {resumen['json']}"
    )
    if resumen["png"] is not None:
        print(f"Captura PNG {resumen['png_bytes']} bytes en {resumen['png']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
