#!/usr/bin/env python3
"""Smoke test local reproducible del stack de producción de Vox (DonWeb).

Uso (desde la raíz del repositorio, con el venv del backend):
    backend/.venv/Scripts/python.exe scripts/smoke_produccion.py    # Windows
    backend/.venv/bin/python scripts/smoke_produccion.py            # Linux/macOS

Opciones:
    --solo-validar   Valida .env.production.example y `docker compose config` sin levantar nada.
    --proyecto       Nombre del proyecto Compose aislado; debe empezar por vox-smoke-
                     (por defecto vox-smoke-t11). Cualquier otro nombre se rechaza para
                     no poder tocar el stack de producción con `down -v`.
    --puerto         Puerto local para Caddy (por defecto, uno libre).
    --espera         Segundos máximos de espera del stack (por defecto 300).

Levanta `docker-compose.prod.yml` + `deploy/smoke/docker-compose.smoke.yml` con
`.env.production.example` en un proyecto aislado, comprueba salud, cabeceras de seguridad,
modo servidor y un Turno completo por WebSocket contra el Proveedor falso, y limpia siempre
contenedores, red, volúmenes e imágenes del proyecto (`down -v --remove-orphans --rmi local`).
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import binascii
import io
import json
import math
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import time
import uuid
import wave
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import httpx
    from websockets.asyncio.client import connect as ws_connect
    from websockets.exceptions import WebSocketException
except ImportError as exc:  # pragma: no cover - solo si se ejecuta sin el venv del backend
    print(
        f"ERROR: faltan dependencias del backend ({exc.name}). "
        "Ejecutá el script con el venv del backend (backend/.venv).",
        file=sys.stderr,
    )
    raise SystemExit(2) from None

RAIZ = Path(__file__).resolve().parents[1]
BACKEND = RAIZ / "backend"
COMPOSE_PROD = "docker-compose.prod.yml"
COMPOSE_SMOKE = "deploy/smoke/docker-compose.smoke.yml"
ENV_PRODUCCION = ".env.production.example"
CADDYFILE_RELATIVO = "deploy/donweb/Caddyfile"

PROYECTO_POR_DEFECTO = "vox-smoke-t11"
PREFIJO_PROYECTO_SMOKE = "vox-smoke-"
CLAVE_FICTICIA = "sk-smoke-fake"
PROVEEDOR_FALSO_URL = "http://fake-provider:8787/v1"
# Respuestas por defecto de tests.fake_provider_server (E2EProvider): sin guion, el
# Proveedor falso transcribe "hola vox" y responde "Hola, soy Vox.".
TRANSCRIPCION_ESPERADA = "hola vox"
RESPUESTA_ESPERADA = "Hola, soy Vox."
VARIABLES_REQUERIDAS_COMPOSE = ("DOMAIN", "POSTGRES_PASSWORD", "CORS_ORIGINS", "OPENAI_API_KEY")
PATRON_VARIABLE = re.compile(r"(?m)^\s*#?\s*([A-Z][A-Z0-9_]*)\s*=")

CABECERAS_SEGURIDAD = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "strict-origin-when-cross-origin",
    "permissions-policy": "microphone=(self), camera=(), geolocation=()",
    "cross-origin-opener-policy": "same-origin",
    "cross-origin-resource-policy": "same-origin",
    "x-permitted-cross-domain-policies": "none",
    "strict-transport-security": "max-age=31536000; includeSubDomains",
}
CSP_ESPERADA = ("default-src 'self'", "frame-ancestors 'none'")


class SmokeError(Exception):
    """Fallo del smoke con un mensaje legible para el operador."""


class DockerNoDisponible(SmokeError):
    """Docker o Docker Compose no están instalados o el daemon no responde."""


# --- Validaciones estáticas (sin levantar el stack) ---


def validar_proyecto(proyecto: str) -> str:
    """Exige un proyecto aislado vox-smoke-* para no borrar el stack de producción."""
    nombre = proyecto.strip()
    if (
        not nombre.startswith(PREFIJO_PROYECTO_SMOKE)
        or len(nombre) <= len(PREFIJO_PROYECTO_SMOKE)
        or any(caracter.isspace() for caracter in nombre)
    ):
        raise SmokeError(
            f"--proyecto debe empezar por {PREFIJO_PROYECTO_SMOKE!r} con un sufijo no vacío "
            f"(p. ej. {PROYECTO_POR_DEFECTO}); recibido {proyecto!r}. Se rechaza para no "
            "poder ejecutar `down -v` sobre el stack de producción."
        )
    return nombre


def variables_documentadas(texto: str) -> set[str]:
    return {coincidencia.group(1) for coincidencia in PATRON_VARIABLE.finditer(texto)}


def faltan_en_env_produccion(texto_env: str, variables: set[str]) -> list[str]:
    return sorted(variables - variables_documentadas(texto_env))


def variables_exigidas_al_backend() -> set[str]:
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    from app.config import Settings

    return {
        nombre.upper()
        for nombre in Settings.model_fields
        if nombre not in {"app_name", "app_version"}
    }


def validar_cobertura_env_produccion() -> None:
    variables = variables_exigidas_al_backend() | set(VARIABLES_REQUERIDAS_COMPOSE)
    texto_env = (RAIZ / ENV_PRODUCCION).read_text(encoding="utf-8")
    faltan = faltan_en_env_produccion(texto_env, variables)
    if faltan:
        raise SmokeError(f"{ENV_PRODUCCION} no documenta: {', '.join(faltan)}")


def servicios_con_puertos(config: dict[str, Any]) -> list[str]:
    servicios: dict[str, Any] = config.get("services", {})
    return sorted(nombre for nombre, servicio in servicios.items() if servicio.get("ports"))


def exigir_solo_caddy_publica(config: dict[str, Any]) -> list[dict[str, Any]]:
    publicados = servicios_con_puertos(config)
    if publicados != ["caddy"]:
        raise SmokeError(
            "Se esperaba que solo caddy publique puertos (db, backend y frontend internos); "
            f"servicios con puertos publicados: {publicados}"
        )
    puertos: list[dict[str, Any]] = list(config["services"]["caddy"]["ports"])
    return puertos


def _ejecutar(
    comando: list[str],
    *,
    env: dict[str, str] | None = None,
    timeout: float = 60,
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            comando,
            cwd=RAIZ,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        programa = comando[0] if comando else "?"
        raise DockerNoDisponible(
            f"No se encontró el comando `{programa}`. "
            "Instalá Docker Desktop/Engine con Docker Compose v2."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise SmokeError(
            f"El comando `{' '.join(comando[:4])} ...` superó el límite de {timeout:.0f} s"
        ) from exc


def verificar_docker_cli() -> None:
    if shutil.which("docker") is None:
        raise DockerNoDisponible(
            "Docker no está disponible: no se encontró el comando `docker` en el PATH."
        )
    resultado = _ejecutar(["docker", "compose", "version"], timeout=20)
    if resultado.returncode != 0:
        detalle = (resultado.stderr or resultado.stdout).strip().splitlines()
        sufijo = f": {detalle[0]}" if detalle else "."
        raise DockerNoDisponible(
            f"Docker Compose v2 no está disponible (`docker compose version` falló){sufijo}"
        )


def verificar_docker_daemon() -> None:
    resultado = _ejecutar(["docker", "version", "--format", "{{.Server.Version}}"], timeout=30)
    if resultado.returncode != 0 or not resultado.stdout.strip():
        detalle = (resultado.stderr or resultado.stdout).strip().splitlines()
        pista = detalle[0] if detalle else "sin detalle"
        raise DockerNoDisponible(
            f"Docker no está disponible: el daemon no responde ({pista}). "
            "Iniciá Docker Desktop/Engine y reintentá."
        )


def _entorno_compose(puerto: int) -> dict[str, str]:
    entorno = dict(os.environ)
    entorno["SMOKE_PORT"] = str(puerto)
    return entorno


def _comando_compose(archivos: list[str], proyecto: str | None) -> list[str]:
    comando = ["docker", "compose"]
    if proyecto:
        comando += ["-p", proyecto]
    comando += ["--env-file", ENV_PRODUCCION]
    for archivo in archivos:
        comando += ["-f", archivo]
    return comando


def _compose(
    archivos: list[str],
    argumentos: list[str],
    *,
    puerto: int,
    proyecto: str | None = None,
    timeout: float = 120,
) -> subprocess.CompletedProcess[str]:
    return _ejecutar(
        [*_comando_compose(archivos, proyecto), *argumentos],
        env=_entorno_compose(puerto),
        timeout=timeout,
    )


def _salida_corta(resultado: subprocess.CompletedProcess[str], lineas: int = 25) -> str:
    texto = (resultado.stderr or resultado.stdout).strip()
    return "\n".join(texto.splitlines()[-lineas:])


def _compose_config(
    archivos: list[str], *, puerto: int, proyecto: str | None = None
) -> dict[str, Any]:
    resultado = _compose(
        archivos,
        ["config", "--format", "json"],
        puerto=puerto,
        proyecto=proyecto,
        timeout=60,
    )
    if resultado.returncode != 0:
        raise SmokeError(
            f"`docker compose ... config` falló para {', '.join(archivos)}:\n"
            f"{_salida_corta(resultado)}"
        )
    try:
        config: dict[str, Any] = json.loads(resultado.stdout)
    except json.JSONDecodeError as exc:
        raise SmokeError(
            f"`docker compose config --format json` no devolvió JSON válido: {exc}"
        ) from exc
    return config


def validar_compose_prod(puerto: int) -> None:
    resultado = _compose([COMPOSE_PROD], ["config", "--quiet"], puerto=puerto)
    if resultado.returncode != 0:
        raise SmokeError(
            f"`docker compose --env-file {ENV_PRODUCCION} -f {COMPOSE_PROD} config --quiet` "
            f"falló:\n{_salida_corta(resultado)}"
        )
    config = _compose_config([COMPOSE_PROD], puerto=puerto)
    puertos = exigir_solo_caddy_publica(config)
    publicados = sorted(int(puerto_c["published"]) for puerto_c in puertos)
    if publicados != [80, 443]:
        raise SmokeError(f"En producción Caddy debería publicar 80 y 443; publica: {publicados}")


def validar_compose_smoke(puerto: int, proyecto: str) -> None:
    archivos = [COMPOSE_PROD, COMPOSE_SMOKE]
    resultado = _compose(archivos, ["config", "--quiet"], puerto=puerto, proyecto=proyecto)
    if resultado.returncode != 0:
        raise SmokeError(
            f"`docker compose --env-file {ENV_PRODUCCION} -f {COMPOSE_PROD} -f {COMPOSE_SMOKE} "
            f"config --quiet` falló:\n{_salida_corta(resultado)}"
        )
    config = _compose_config(archivos, puerto=puerto, proyecto=proyecto)
    puertos = exigir_solo_caddy_publica(config)
    origen = f"http://127.0.0.1:{puerto}"
    if len(puertos) != 1:
        raise SmokeError(f"El override de smoke debe publicar un solo puerto de Caddy: {puertos}")
    unico = puertos[0]
    if (
        unico.get("host_ip") != "127.0.0.1"
        or int(unico.get("target", 0)) != puerto
        or int(unico.get("published", 0)) != puerto
    ):
        raise SmokeError(
            f"El override de smoke debe publicar 127.0.0.1:{puerto} en loopback: {unico}"
        )

    servicios: dict[str, Any] = config.get("services", {})
    caddy = servicios.get("caddy", {})
    if caddy.get("environment", {}).get("DOMAIN") != origen:
        raise SmokeError(
            f"El Caddyfile real debe recibir DOMAIN={origen} en el smoke; "
            f"recibe {caddy.get('environment', {}).get('DOMAIN')!r}"
        )
    montajes = [
        montaje
        for montaje in caddy.get("volumes", [])
        if montaje.get("target") == "/etc/caddy/Caddyfile"
    ]
    if not montajes or not str(montajes[0].get("source", "")).replace("\\", "/").endswith(
        CADDYFILE_RELATIVO
    ):
        raise SmokeError(f"El smoke debe montar el Caddyfile real {CADDYFILE_RELATIVO}")

    backend_env: dict[str, Any] = servicios.get("backend", {}).get("environment", {})
    esperado_backend = {
        "OPENAI_API_KEY": CLAVE_FICTICIA,
        "OPENAI_BASE_URL": PROVEEDOR_FALSO_URL,
        "WEB_SEARCH_PROVIDER": "none",
        "CORS_ORIGINS": origen,
    }
    for clave, valor in esperado_backend.items():
        if backend_env.get(clave) != valor:
            raise SmokeError(
                f"El override de smoke debe fijar {clave}={valor}; "
                f"valor efectivo: {backend_env.get(clave)!r}"
            )
    if "fake-provider" not in servicios:
        raise SmokeError("El override de smoke debe definir el servicio fake-provider")


def puerto_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


# --- Stack en Docker ---


def construir_imagenes(proyecto: str, puerto: int) -> None:
    resultado = _compose(
        [COMPOSE_PROD, COMPOSE_SMOKE],
        ["build"],
        puerto=puerto,
        proyecto=proyecto,
        timeout=1800,
    )
    if resultado.returncode != 0:
        raise SmokeError(f"La construcción de imágenes falló:\n{_salida_corta(resultado, 30)}")


def levantar_stack(proyecto: str, puerto: int, espera: float) -> None:
    resultado = _compose(
        [COMPOSE_PROD, COMPOSE_SMOKE],
        ["up", "-d", "--wait", "--wait-timeout", str(int(espera))],
        puerto=puerto,
        proyecto=proyecto,
        timeout=espera + 120,
    )
    if resultado.returncode != 0:
        raise SmokeError(f"`docker compose up -d --wait` falló:\n{_salida_corta(resultado, 30)}")


def esperar_ready(origen: str, espera: float) -> None:
    limite = time.monotonic() + espera
    ultimo = "sin respuesta"
    with httpx.Client(base_url=origen, trust_env=False, timeout=5.0) as client:
        while time.monotonic() < limite:
            try:
                respuesta = client.get("/api/ready")
                if respuesta.status_code == 200 and respuesta.json().get("status") == "ready":
                    return
                ultimo = f"HTTP {respuesta.status_code}"
            except (httpx.HTTPError, ValueError) as exc:
                ultimo = type(exc).__name__
            time.sleep(1.0)
    raise SmokeError(f"{origen}/api/ready no respondió listo en {espera:.0f} s ({ultimo})")


def bajar_stack(proyecto: str, puerto: int) -> str | None:
    validar_proyecto(proyecto)
    try:
        resultado = _compose(
            [COMPOSE_PROD, COMPOSE_SMOKE],
            ["down", "--volumes", "--remove-orphans", "--rmi", "local", "--timeout", "10"],
            puerto=puerto,
            proyecto=proyecto,
            timeout=120,
        )
    except SmokeError as exc:
        return str(exc)
    if resultado.returncode != 0:
        return _salida_corta(resultado) or f"código {resultado.returncode}"

    restantes: list[str] = []
    filtro = f"label=com.docker.compose.project={proyecto}"
    for etiqueta, comando in (
        ("contenedores", ["docker", "ps", "-aq", "--filter", filtro]),
        ("redes", ["docker", "network", "ls", "-q", "--filter", filtro]),
        ("volúmenes", ["docker", "volume", "ls", "-q", "--filter", filtro]),
        ("imágenes", ["docker", "image", "ls", "-q", "--filter", filtro]),
    ):
        listado = _ejecutar(comando, timeout=30)
        if listado.returncode == 0 and listado.stdout.strip():
            restantes.append(f"{etiqueta}: {' '.join(listado.stdout.split())}")
    if restantes:
        return "quedaron recursos del proyecto: " + "; ".join(restantes)
    return None


def diagnostico(proyecto: str, puerto: int) -> str:
    partes: list[str] = []
    for etiqueta, argumentos in (
        ("ps", ["ps"]),
        ("logs", ["logs", "--no-color", "--tail", "60"]),
    ):
        try:
            resultado = _compose(
                [COMPOSE_PROD, COMPOSE_SMOKE],
                argumentos,
                puerto=puerto,
                proyecto=proyecto,
                timeout=60,
            )
        except SmokeError as exc:
            partes.append(f"(no se pudo obtener {etiqueta}: {exc})")
            continue
        salida = (resultado.stdout + resultado.stderr).strip()
        if salida:
            partes.append(f"--- docker compose {etiqueta} ---\n{salida[-4000:]}")
    return "\n".join(partes)


# --- Comprobaciones HTTP contra el origen público del smoke (Caddy -> Nginx -> backend) ---


def _cliente(origen: str) -> httpx.Client:
    return httpx.Client(base_url=origen, trust_env=False, timeout=15.0)


def verificar_spa_y_cabeceras(origen: str) -> None:
    with _cliente(origen) as client:
        respuesta = client.get("/")
        if respuesta.status_code != 200:
            raise SmokeError(f"GET / devolvió {respuesta.status_code}")
        tipo = respuesta.headers.get("content-type", "")
        if "text/html" not in tipo:
            raise SmokeError(f"GET / no devolvió HTML (content-type: {tipo!r})")
        cuerpo = respuesta.text
        for marcador in ('<div id="root">', "Vox", "<script"):
            if marcador not in cuerpo:
                raise SmokeError(f"GET / no parece la SPA de Vox (falta {marcador!r})")

        for ruta in ("/", "/api/health"):
            revisada = client.get(ruta)
            if revisada.status_code != 200:
                raise SmokeError(f"GET {ruta} devolvió {revisada.status_code} al revisar cabeceras")
            for cabecera, valor in CABECERAS_SEGURIDAD.items():
                actual = revisada.headers.get(cabecera)
                if actual != valor:
                    raise SmokeError(
                        f"{ruta}: cabecera {cabecera} esperada {valor!r}, recibida {actual!r}"
                    )
            csp = revisada.headers.get("content-security-policy", "")
            for fragmento in CSP_ESPERADA:
                if fragmento not in csp:
                    raise SmokeError(f"{ruta}: Content-Security-Policy inesperada: {csp!r}")


def verificar_health(origen: str) -> None:
    with _cliente(origen) as client:
        respuesta = client.get("/api/health")
    if respuesta.status_code != 200:
        raise SmokeError(
            f"GET /api/health devolvió {respuesta.status_code}: {respuesta.text[:200]}"
        )
    datos = respuesta.json()
    if datos.get("status") != "ok" or "version" not in datos:
        raise SmokeError(f"GET /api/health inesperado: {datos}")


def verificar_ready(origen: str) -> None:
    with _cliente(origen) as client:
        respuesta = client.get("/api/ready")
    if respuesta.status_code != 200:
        raise SmokeError(f"GET /api/ready devolvió {respuesta.status_code}: {respuesta.text[:200]}")
    datos = respuesta.json()
    if datos.get("status") != "ready":
        raise SmokeError(f"GET /api/ready inesperado: {datos}")


def verificar_defaults(origen: str) -> None:
    with _cliente(origen) as client:
        respuesta = client.get("/api/provider/defaults")
    if respuesta.status_code != 200:
        raise SmokeError(
            f"GET /api/provider/defaults devolvió {respuesta.status_code}: {respuesta.text[:200]}"
        )
    datos = respuesta.json()
    if datos.get("clave_origen") != "servidor":
        raise SmokeError(
            f"Se esperaba clave_origen=servidor y se recibió {datos.get('clave_origen')!r}"
        )
    if datos.get("usar_busqueda_web_nativa") is not False:
        raise SmokeError(
            f"WEB_SEARCH_PROVIDER=none debería desactivar la búsqueda web nativa: {datos}"
        )
    if datos.get("base_url") != PROVEEDOR_FALSO_URL:
        raise SmokeError(
            f"El backend no apunta al Proveedor falso: base_url={datos.get('base_url')!r}"
        )
    if CLAVE_FICTICIA in respuesta.text:
        raise SmokeError("GET /api/provider/defaults expuso la Clave del servidor")


def verificar_validate(origen: str) -> None:
    carga = {
        "preset": "openai",
        "base_url": None,
        "clave": "sk-smoke-visitante-fake",
        "modelos": {"chat": "x", "stt": "x", "tts": "x", "embeddings": "x"},
        "voces": {"es": "nova", "en": "alloy"},
        "usar_busqueda_web_nativa": False,
    }
    with _cliente(origen) as client:
        respuesta = client.post("/api/provider/validate", json=carga)
    if respuesta.status_code != 403:
        raise SmokeError(
            "POST /api/provider/validate debía responder 403 en modo servidor y respondió "
            f"{respuesta.status_code}: {respuesta.text[:200]}"
        )
    datos = respuesta.json()
    if datos.get("error", {}).get("code") != "peticion_invalida":
        raise SmokeError(f"POST /api/provider/validate devolvió un error inesperado: {datos}")


# --- Turno completo por WebSocket (mismo origen: Caddy -> Nginx -> backend) ---


def wav_corto() -> bytes:
    frecuencia = 440.0
    tasa = 16000
    duracion = 0.15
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


def _validar_eventos_turno(eventos: list[dict[str, Any]]) -> None:
    tipos = [evento.get("type") for evento in eventos]
    fallos = [evento for evento in eventos if evento.get("type") in {"turn.failed", "error"}]
    if fallos:
        raise SmokeError(f"El Turno falló: {fallos[0]}")
    requeridos = [
        "turn.accepted",
        "transcript.user",
        "assistant.delta",
        "assistant.audio",
        "assistant.done",
    ]
    faltan = [tipo for tipo in requeridos if tipo not in tipos]
    if faltan:
        raise SmokeError(f"Faltaron eventos del Turno: {faltan} (recibidos: {tipos})")
    posiciones = [tipos.index(tipo) for tipo in requeridos]
    if posiciones != sorted(posiciones):
        raise SmokeError(f"Los eventos del Turno llegaron fuera de orden: {tipos}")

    aceptado = eventos[tipos.index("turn.accepted")]
    turno_id = aceptado.get("turno_id")
    if not turno_id or not aceptado.get("conversacion_id"):
        raise SmokeError(f"turn.accepted sin turno_id o conversacion_id: {aceptado}")
    for evento in eventos:
        if "turno_id" in evento and evento["turno_id"] != turno_id:
            raise SmokeError(f"Evento con turno_id distinto: {evento}")

    transcripcion = eventos[tipos.index("transcript.user")]
    if transcripcion.get("text") != TRANSCRIPCION_ESPERADA:
        raise SmokeError(f"Transcripción inesperada: {transcripcion.get('text')!r}")
    deltas = "".join(
        str(evento.get("delta", ""))
        for evento in eventos
        if evento.get("type") == "assistant.delta"
    )
    if deltas != RESPUESTA_ESPERADA:
        raise SmokeError(f"Texto del asistente inesperado: {deltas!r}")

    audios = [evento for evento in eventos if evento.get("type") == "assistant.audio"]
    if not audios:
        raise SmokeError("El Turno no emitió audio del asistente")
    for audio in audios:
        if audio.get("mime") != "audio/wav":
            raise SmokeError(f"Audio con mime inesperado: {audio.get('mime')!r}")
        try:
            datos = base64.b64decode(str(audio.get("audio_b64", "")), validate=True)
        except (ValueError, binascii.Error) as exc:
            raise SmokeError("assistant.audio no trae audio_b64 válido") from exc
        if len(datos) < 44 or datos[:4] != b"RIFF" or datos[8:12] != b"WAVE":
            raise SmokeError("assistant.audio no contiene un WAV válido")

    hecho = eventos[tipos.index("assistant.done")]
    if hecho.get("status") != "completado":
        raise SmokeError(f"assistant.done con estado inesperado: {hecho.get('status')!r}")
    if hecho.get("text") != RESPUESTA_ESPERADA:
        raise SmokeError(f"Texto final inesperado en assistant.done: {hecho.get('text')!r}")
    if CLAVE_FICTICIA in json.dumps(eventos, ensure_ascii=False):
        raise SmokeError("Los eventos del Turno expusieron la Clave del servidor")


async def _verificar_turno_ws(origen: str, *, segundos: float) -> None:
    url = origen.replace("http://", "ws://", 1).rstrip("/") + "/ws/conversation"
    perfil_id = str(uuid.uuid4())
    eventos: list[dict[str, Any]] = []
    async with asyncio.timeout(segundos):
        async with ws_connect(
            url,
            origin=origen,
            proxy=None,
            open_timeout=10,
            close_timeout=5,
            max_size=8 * 1024 * 1024,
        ) as ws:
            await ws.send(
                json.dumps(
                    {
                        "type": "session.init",
                        "perfil_id": perfil_id,
                        "idioma": "es",
                        "zona_horaria": "Europe/Madrid",
                    }
                )
            )
            listo = json.loads(await ws.recv())
            if listo.get("type") != "session.ready":
                raise SmokeError(f"session.init no devolvió session.ready: {listo}")
            if listo.get("clave_origen") != "servidor":
                raise SmokeError(
                    "El WebSocket no está en modo servidor: "
                    f"clave_origen={listo.get('clave_origen')!r}"
                )
            await ws.send(
                json.dumps(
                    {
                        "type": "utterance",
                        "mime": "audio/wav",
                        "modo": "pulsar_para_hablar",
                    }
                )
            )
            await ws.send(wav_corto())
            while True:
                mensaje = await ws.recv()
                if isinstance(mensaje, bytes):
                    raise SmokeError("El servidor envió un mensaje binario inesperado en el Turno")
                evento: dict[str, Any] = json.loads(mensaje)
                eventos.append(evento)
                if evento.get("type") in {"assistant.done", "turn.failed", "error"}:
                    break
    _validar_eventos_turno(eventos)


def verificar_turno_websocket(origen: str, *, segundos: float = 60.0) -> None:
    try:
        asyncio.run(_verificar_turno_ws(origen, segundos=segundos))
    except TimeoutError as exc:
        raise SmokeError(f"El Turno por WebSocket no terminó en {segundos:.0f} s") from exc
    except (WebSocketException, OSError) as exc:
        raise SmokeError(f"Error de WebSocket contra {origen}/ws/conversation: {exc}") from exc


# --- Orquestación ---


@dataclass
class Registro:
    checks: list[tuple[str, float]] = field(default_factory=list)

    def ejecutar(self, nombre: str, accion: Callable[[], None]) -> None:
        print(f"  ... {nombre}", end="", flush=True)
        inicio = time.perf_counter()
        try:
            accion()
        except Exception:
            print(f" FALLO ({time.perf_counter() - inicio:.2f} s)", flush=True)
            raise
        duracion = time.perf_counter() - inicio
        self.checks.append((nombre, duracion))
        print(f" OK ({duracion:.2f} s)", flush=True)


def ejecutar(args: argparse.Namespace) -> int:
    proyecto: str = validar_proyecto(args.proyecto)
    puerto: int = args.puerto or puerto_libre()
    origen = f"http://127.0.0.1:{puerto}"
    registro = Registro()
    inicio_total = time.perf_counter()
    print(f"Smoke local de producción de Vox (proyecto={proyecto}, origen={origen})")

    print("Validaciones estáticas:")
    registro.ejecutar(
        "Cobertura de variables de .env.production.example",
        validar_cobertura_env_produccion,
    )
    verificar_docker_cli()
    registro.ejecutar(
        "docker compose config de producción (solo Caddy publica 80/443)",
        lambda: validar_compose_prod(puerto),
    )
    registro.ejecutar(
        "docker compose config con override de smoke (solo Caddy en loopback)",
        lambda: validar_compose_smoke(puerto, proyecto),
    )
    if args.solo_validar:
        print("Validación estática OK: no se levantó el stack.")
        return 0

    verificar_docker_daemon()
    print("Stack de producción aislado:")
    fallo: SmokeError | None = None
    texto_diagnostico = ""
    limpieza_error: str | None = None
    try:
        registro.ejecutar(
            "Construir imágenes (puede tardar la primera vez)",
            lambda: construir_imagenes(proyecto, puerto),
        )
        registro.ejecutar(
            "Levantar contenedores (up -d --wait)",
            lambda: levantar_stack(proyecto, puerto, args.espera),
        )
        registro.ejecutar("Esperar /api/ready", lambda: esperar_ready(origen, args.espera))
        registro.ejecutar(
            "GET / sirve la SPA con cabeceras de seguridad",
            lambda: verificar_spa_y_cabeceras(origen),
        )
        registro.ejecutar("GET /api/health responde 200", lambda: verificar_health(origen))
        registro.ejecutar("GET /api/ready responde 200", lambda: verificar_ready(origen))
        registro.ejecutar(
            "GET /api/provider/defaults en modo servidor", lambda: verificar_defaults(origen)
        )
        registro.ejecutar(
            "POST /api/provider/validate responde 403", lambda: verificar_validate(origen)
        )
        registro.ejecutar(
            "Turno completo por WebSocket sin Clave del visitante",
            lambda: verificar_turno_websocket(origen, segundos=max(args.espera, 60.0)),
        )
    except SmokeError as exc:
        fallo = exc
        texto_diagnostico = diagnostico(proyecto, puerto)
    except httpx.HTTPError as exc:
        fallo = SmokeError(f"Error HTTP contra {origen}: {type(exc).__name__}: {exc}")
        texto_diagnostico = diagnostico(proyecto, puerto)
    finally:
        print("  ... Limpiar stack (down -v --remove-orphans --rmi local)", end="", flush=True)
        inicio_limpieza = time.perf_counter()
        limpieza_error = bajar_stack(proyecto, puerto)
        if limpieza_error is None:
            print(f" OK ({time.perf_counter() - inicio_limpieza:.2f} s)", flush=True)
        else:
            print(f" FALLO ({time.perf_counter() - inicio_limpieza:.2f} s)", flush=True)

    if fallo is not None:
        print(f"\nFALLO: {fallo}", file=sys.stderr)
        if texto_diagnostico:
            print(texto_diagnostico, file=sys.stderr)
        if limpieza_error is not None:
            print(
                f"AVISO: la limpieza del proyecto quedó incompleta: {limpieza_error}",
                file=sys.stderr,
            )
        return 1
    if limpieza_error is not None:
        print(
            f"\nFALLO: la limpieza del proyecto {proyecto} quedó incompleta: {limpieza_error}",
            file=sys.stderr,
        )
        return 1

    total = time.perf_counter() - inicio_total
    print(
        f"\nSmoke OK: {len(registro.checks)} verificaciones en {total:.1f} s; "
        f"proyecto {proyecto} limpio."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description="Smoke test local reproducible del stack de producción de Vox (DonWeb)."
    )
    parser.add_argument(
        "--proyecto",
        default=PROYECTO_POR_DEFECTO,
        help=(
            f"Proyecto Compose aislado; debe empezar por {PREFIJO_PROYECTO_SMOKE} "
            f"(por defecto {PROYECTO_POR_DEFECTO})."
        ),
    )
    parser.add_argument(
        "--puerto",
        type=int,
        default=0,
        help="Puerto local para Caddy (por defecto, uno libre).",
    )
    parser.add_argument(
        "--espera",
        type=float,
        default=300.0,
        help="Segundos máximos de espera del stack (por defecto 300).",
    )
    parser.add_argument(
        "--solo-validar",
        action="store_true",
        help="Solo valida .env.production.example y docker compose config; no levanta el stack.",
    )
    args = parser.parse_args(argv)
    if not 0 <= args.puerto <= 65535:
        parser.error("--puerto debe estar entre 0 y 65535")
    if args.espera <= 0:
        parser.error("--espera debe ser mayor que 0")
    try:
        return ejecutar(args)
    except DockerNoDisponible as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        return 2
    except SmokeError as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrumpido por el usuario.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
