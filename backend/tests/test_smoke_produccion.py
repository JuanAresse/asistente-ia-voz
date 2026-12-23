"""Validaciones estáticas del smoke local de producción (sin levantar el stack)."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT_SMOKE = RAIZ / "scripts" / "smoke_produccion.py"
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


def _cargar_script_smoke() -> Any:
    especificacion = importlib.util.spec_from_file_location("smoke_produccion", SCRIPT_SMOKE)
    assert especificacion is not None and especificacion.loader is not None
    modulo = importlib.util.module_from_spec(especificacion)
    sys.modules[especificacion.name] = modulo
    especificacion.loader.exec_module(modulo)
    return modulo


def test_script_smoke_detecta_variables_faltantes_en_env_production() -> None:
    modulo = _cargar_script_smoke()
    texto_env = "DOMAIN=vox.example\n# OPENAI_API_KEY=oc_sk_x\n"

    assert modulo.faltan_en_env_produccion(texto_env, {"DOMAIN", "OPENAI_API_KEY"}) == []
    assert modulo.faltan_en_env_produccion(
        texto_env, {"DOMAIN", "CORS_ORIGINS", "OPENAI_API_KEY"}
    ) == ["CORS_ORIGINS"]


def test_script_smoke_rechaza_que_otro_servicio_publique_puertos() -> None:
    modulo = _cargar_script_smoke()
    config_valida = {
        "services": {
            "db": {},
            "backend": {},
            "caddy": {"ports": [{"target": 80, "published": "80"}]},
        }
    }
    config_invalida = {
        "services": {
            "backend": {"ports": [{"target": 8000, "published": "8000"}]},
            "caddy": {"ports": [{"target": 80, "published": "80"}]},
        }
    }

    assert modulo.exigir_solo_caddy_publica(config_valida) == [{"target": 80, "published": "80"}]
    with pytest.raises(modulo.SmokeError, match="backend"):
        modulo.exigir_solo_caddy_publica(config_invalida)


@requiere_compose
def test_script_smoke_solo_validar_comprueba_entorno_y_compose() -> None:
    resultado = subprocess.run(
        [sys.executable, str(SCRIPT_SMOKE), "--solo-validar", "--puerto", PUERTO_SMOKE],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "OK" in resultado.stdout
    assert "no se levantó el stack" in resultado.stdout


def test_script_smoke_rechaza_proyecto_que_no_sea_vox_smoke() -> None:
    modulo = _cargar_script_smoke()
    assert modulo.validar_proyecto("vox-smoke-t11") == "vox-smoke-t11"
    for invalido in ("vox", "vox-prod", "vox-produccion", "smoke-t11", "vox-smoke-", "otro"):
        with pytest.raises(modulo.SmokeError, match="vox-smoke-"):
            modulo.validar_proyecto(invalido)
    with pytest.raises(modulo.SmokeError, match="vox-smoke-"):
        modulo.bajar_stack("vox", PUERTO_SMOKE)


def test_script_smoke_cli_rechaza_proyecto_vox_sin_tocar_docker() -> None:
    resultado = subprocess.run(
        [sys.executable, str(SCRIPT_SMOKE), "--solo-validar", "--proyecto", "vox"],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )
    assert resultado.returncode != 0
    assert "ERROR" in resultado.stderr
    assert "vox-smoke-" in resultado.stderr
    assert "Traceback" not in resultado.stderr


def test_script_smoke_falla_con_mensaje_claro_si_docker_no_esta_disponible() -> None:
    resultado = subprocess.run(
        [sys.executable, str(SCRIPT_SMOKE), "--solo-validar"],
        cwd=RAIZ,
        env={**os.environ, "PATH": ""},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )

    assert resultado.returncode == 2
    assert "Docker no está disponible" in resultado.stderr
    assert "Traceback" not in resultado.stderr


@requiere_compose
def test_script_smoke_falla_con_mensaje_claro_si_el_daemon_no_responde() -> None:
    entorno = {clave: valor for clave, valor in os.environ.items() if clave != "DOCKER_CONTEXT"}
    entorno["DOCKER_HOST"] = "tcp://127.0.0.1:1"
    resultado = subprocess.run(
        [sys.executable, str(SCRIPT_SMOKE), "--puerto", PUERTO_SMOKE],
        cwd=RAIZ,
        env=entorno,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )

    assert resultado.returncode == 2
    assert "el daemon no responde" in resultado.stderr
    assert "Traceback" not in resultado.stderr
