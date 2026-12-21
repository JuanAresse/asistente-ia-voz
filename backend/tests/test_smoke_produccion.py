"""Validaciones estáticas del smoke local de producción (sin levantar el stack)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ = Path(__file__).resolve().parents[2]
COMPOSE_PROD = "docker-compose.prod.yml"
COMPOSE_SMOKE = "deploy/smoke/docker-compose.smoke.yml"
ENV_PRODUCCION = ".env.production.example"
PUERTO_SMOKE = "18437"


def _compose_disponible() -> bool:
    if shutil.which("docker") is None:
        return False
    resultado = subprocess.run(
        ["docker", "compose", "version"], capture_output=True, text=True, check=False
    )
    return resultado.returncode == 0


requiere_compose = pytest.mark.skipif(
    not _compose_disponible(), reason="Requiere Docker CLI con el plugin Compose v2"
)


def _compose_config(archivos: list[str], *, puerto: str = PUERTO_SMOKE) -> dict[str, Any]:
    comando = ["docker", "compose", "--env-file", ENV_PRODUCCION]
    for archivo in archivos:
        comando += ["-f", archivo]
    comando += ["config", "--format", "json"]
    entorno = {**os.environ, "SMOKE_PORT": puerto}
    resultado = subprocess.run(
        comando, cwd=RAIZ, env=entorno, capture_output=True, text=True, check=False
    )
    assert resultado.returncode == 0, resultado.stderr
    cargado: dict[str, Any] = json.loads(resultado.stdout)
    return cargado


def _servicios_con_puertos_publicados(config: dict[str, Any]) -> list[str]:
    return sorted(
        nombre for nombre, servicio in config["services"].items() if servicio.get("ports")
    )


@requiere_compose
def test_compose_prod_solo_publica_puertos_de_caddy() -> None:
    config = _compose_config([COMPOSE_PROD])

    assert _servicios_con_puertos_publicados(config) == ["caddy"]
    publicados = sorted(int(puerto["published"]) for puerto in config["services"]["caddy"]["ports"])
    assert publicados == [80, 443]


@requiere_compose
def test_override_de_smoke_publica_solo_caddy_en_loopback_y_apunta_al_proveedor_falso() -> None:
    config = _compose_config([COMPOSE_PROD, COMPOSE_SMOKE], puerto=PUERTO_SMOKE)

    assert _servicios_con_puertos_publicados(config) == ["caddy"]
    assert config["services"]["caddy"]["ports"] == [
        {
            "mode": "ingress",
            "host_ip": "127.0.0.1",
            "target": int(PUERTO_SMOKE),
            "published": PUERTO_SMOKE,
            "protocol": "tcp",
        }
    ]
    origen = f"http://127.0.0.1:{PUERTO_SMOKE}"
    assert config["services"]["caddy"]["environment"]["DOMAIN"] == origen
    assert config["services"]["caddy"]["volumes"][0]["source"].endswith(
        str(Path("deploy") / "donweb" / "Caddyfile")
    )

    backend = config["services"]["backend"]
    entorno = backend["environment"]
    assert entorno["OPENAI_API_KEY"] == "sk-smoke-fake"
    assert entorno["OPENAI_BASE_URL"] == "http://fake-provider:8787/v1"
    assert entorno["WEB_SEARCH_PROVIDER"] == "none"
    assert entorno["CORS_ORIGINS"] == origen
    assert set(backend["depends_on"]) == {"db", "fake-provider"}
    assert backend["depends_on"]["fake-provider"]["condition"] == "service_healthy"

    proveedor_falso = config["services"]["fake-provider"]
    assert proveedor_falso["build"]["context"].endswith(str(Path("backend")))
    montajes = {montaje["target"]: montaje["source"] for montaje in proveedor_falso["volumes"]}
    assert montajes["/app/tests"].endswith(str(Path("backend") / "tests"))
    assert "healthcheck" in proveedor_falso
