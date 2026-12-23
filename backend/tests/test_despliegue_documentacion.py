"""Pruebas estáticas del runbook de activación, wizard y checklist deploy-ready."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
DEPLOY = RAIZ / "docs" / "deploy.md"
WIZARD = RAIZ / "scripts" / "wizard_activacion_vox.sh"
SMOKE = RAIZ / "scripts" / "smoke_produccion.py"
OBSERVABILIDAD = RAIZ / "docs" / "observabilidad.md"
DEPLOY_YML = RAIZ / ".github" / "workflows" / "deploy.yml"
README_ES = RAIZ / "README.md"
README_EN = RAIZ / "README.en.md"
GITIGNORE = RAIZ / ".gitignore"

VALORES_CLAVE = (
    "DONWEB_HOST",
    "DONWEB_PORT",
    "DONWEB_USER",
    "DONWEB_SSH_PRIVATE_KEY",
    "DEPLOY_ENABLED",
    "PUBLIC_URL",
    "OPENAI_API_KEY",
    "oc_sk_",
    "DOMAIN",
    "CORS_ORIGINS",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_DB",
)
VARIABLES_ENV = (
    "DOMAIN",
    "CORS_ORIGINS",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_DB",
    "OPENAI_API_KEY",
)
SECRETOS_GITHUB = (
    "DONWEB_HOST",
    "DONWEB_PORT",
    "DONWEB_USER",
    "DONWEB_SSH_PRIVATE_KEY",
)
VARIABLES_GITHUB = ("DEPLOY_ENABLED", "PUBLIC_URL", "DONWEB_APP_DIR")
SECRETOS_QUE_NO_SE_IMPRIMEN = ("OPENAI_API_KEY", "POSTGRES_PASSWORD", "DONWEB_SSH_PRIVATE_KEY")


@lru_cache
def _bash_funcional() -> str | None:
    """Devuelve un bash que ejecuta de verdad (en Windows el stub de WSL puede fallar)."""
    candidatos: list[str] = []
    en_path = shutil.which("bash")
    if en_path:
        candidatos.append(en_path)
    if os.name == "nt":
        candidatos += [
            r"C:\Program Files\Git\bin\bash.exe",
            r"C:\Program Files\Git\usr\bin\bash.exe",
            r"C:\Program Files (x86)\Git\bin\bash.exe",
        ]
    for candidato in dict.fromkeys(candidatos):
        try:
            resultado = subprocess.run(
                [candidato, "-c", "exit 0"],
                capture_output=True,
                text=True,
                check=False,
                timeout=15,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if resultado.returncode == 0:
            return candidato
    return None


def _leer(ruta: Path) -> str:
    return ruta.read_text(encoding="utf-8")


def _subseccion(texto: str, titulo: str) -> str:
    inicio = texto.index(titulo)
    resto = texto[inicio + len(titulo) :]
    siguiente = re.search(r"(?m)^#{2,3} ", resto)
    return resto[: siguiente.start()] if siguiente else resto


def _items_checklist(texto: str) -> list[tuple[bool, str]]:
    return [
        (marcado.lower() == "x", contenido.strip())
        for marcado, contenido in re.findall(r"(?m)^- \[([ xX])\] (.+)$", texto)
    ]


def test_wizard_existe_es_ejecutable_y_tiene_sintaxis_bash_valida() -> None:
    assert WIZARD.exists(), "Falta scripts/wizard_activacion_vox.sh"
    texto = _leer(WIZARD)
    assert texto.startswith("#!/usr/bin/env bash\n")

    if os.name != "nt":
        assert os.access(WIZARD, os.X_OK), "El wizard debe ser ejecutable (chmod +x)"
    else:
        git = shutil.which("git")
        assert git is not None, "Se necesita git para verificar el modo ejecutable en Windows"
        assert (RAIZ / ".git").exists(), "El test debe correr dentro del repositorio git"
        modo = subprocess.run(
            [git, "ls-files", "--stage", "scripts/wizard_activacion_vox.sh"],
            cwd=RAIZ,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=30,
        )
        assert modo.returncode == 0
        assert modo.stdout.split()[:1] == ["100755"], (
            f"El modo ejecutable debe estar registrado en git (100755): {modo.stdout.strip()!r}"
        )

    bash = _bash_funcional()
    if bash is None:
        pytest.skip("No hay un bash funcional disponible para validar la sintaxis del wizard")
    resultado = subprocess.run(
        [bash, "-n", str(WIZARD)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=30,
    )
    assert resultado.returncode == 0, resultado.stderr


def test_wizard_pasa_shellcheck_si_esta_disponible() -> None:
    shellcheck = shutil.which("shellcheck")
    if shellcheck is None:
        pytest.skip("shellcheck no está instalado en este entorno")
    resultado = subprocess.run(
        [shellcheck, "--shell=bash", str(WIZARD)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr


def test_wizard_es_idempotente_captura_oculto_y_coincide_con_el_workflow() -> None:
    texto = _leer(WIZARD)
    workflow = _leer(DEPLOY_YML)

    secretos_ci = set(re.findall(r"secrets\.([A-Z][A-Z0-9_]*)", workflow))
    variables_ci = set(re.findall(r"vars\.([A-Z][A-Z0-9_]*)", workflow))
    assert secretos_ci == set(SECRETOS_GITHUB)
    assert variables_ci == set(VARIABLES_GITHUB)

    secretos_wizard = set(re.findall(r"(?m)^\s*set_secret\s+([A-Z][A-Z0-9_]*)", texto))
    variables_wizard = set(re.findall(r"(?m)^\s*set_var\s+([A-Z][A-Z0-9_]*)", texto))
    assert secretos_wizard == secretos_ci
    assert variables_wizard == variables_ci

    # Cada valor de .env.production se captura y se persiste con write_env.
    for variable in VARIABLES_ENV:
        assert re.search(rf"(?m)^\s*write_env\s+{variable}\b", texto), (
            f"El wizard no persiste {variable} con write_env"
        )
    assert re.search(r"(?m)^\s*ask_secret\s+OPENAI_API_KEY\b", texto)
    assert re.search(r"(?m)^\s*ask_secret\s+POSTGRES_PASSWORD\b", texto)
    assert "oc_sk_" in texto
    assert "chmod 600" in texto
    assert "set -x" not in texto

    totales = re.findall(r"(?m)^TOTAL_STAGES=(\d+)$", texto)
    assert totales, "Falta TOTAL_STAGES en el wizard"
    etapas = re.findall(r'(?m)^\s*stage "(.+)"$', texto)
    assert len(etapas) == int(totales[-1]) == 9

    # Ningún valor secreto se imprime por pantalla.
    for numero, linea in enumerate(texto.splitlines(), 1):
        if re.match(r"\s*(?:say|step|note|warn|echo|printf)\b", linea):
            for secreto in SECRETOS_QUE_NO_SE_IMPRIMEN:
                assert f"${secreto}" not in linea and f"${{{secreto}" not in linea, (
                    f"La línea {numero} del wizard imprime el secreto {secreto}: {linea}"
                )


def test_deploy_runbook_ordenado_enlaza_wizard_smoke_y_observabilidad() -> None:
    texto = _leer(DEPLOY)
    assert WIZARD.exists() and SMOKE.exists() and OBSERVABILIDAD.exists()
    for enlace in (
        "../scripts/wizard_activacion_vox.sh",
        "../scripts/smoke_produccion.py",
        "observabilidad.md",
        "../deploy/observabilidad/docker-compose.otel.yml",
    ):
        assert enlace in texto, f"docs/deploy.md no enlaza {enlace}"
    for ruta in ("scripts/wizard_activacion_vox.sh", "scripts/smoke_produccion.py"):
        assert ruta in texto
    assert "bash scripts/wizard_activacion_vox.sh" in texto
    assert "bash -n" in texto
    assert "12/12" in texto and "vox-smoke-t11" in texto

    for valor in VALORES_CLAVE:
        assert valor in texto, f"docs/deploy.md no menciona {valor}"

    encabezados = re.findall(r"(?m)^## (.+)$", texto)
    orden = (
        "Runbook de activación",
        "Contratar el Cloud Server",
        "Llave SSH",
        "DNS",
        "Firewall Virtual",
        "Preparar el servidor",
        ".env.production",
        "OpenCode Console",
        "GitHub Actions",
        "verificación pública",
        "Rollback",
        "Smoke local",
        "Observabilidad",
        "Checklist final",
    )
    indices: list[int] = []
    for clave in orden:
        encontrados = [
            i for i, encabezado in enumerate(encabezados) if clave.lower() in encabezado.lower()
        ]
        assert encontrados, f"Falta una sección del runbook que contenga {clave!r}"
        indices.append(encontrados[0])
    assert indices == sorted(indices) and len(set(indices)) == len(indices), (
        f"Las secciones del runbook no están en orden: {encabezados}"
    )


def test_checklist_final_separa_verificado_de_pendiente() -> None:
    texto = _leer(DEPLOY)
    verificado = _subseccion(texto, "### 13.1 Verificado en local y en CI-config")
    pendiente = _subseccion(
        texto, "### 13.2 Pendiente de servicios pagos y credenciales del propietario"
    )

    items_verificados = _items_checklist(verificado)
    items_pendientes = _items_checklist(pendiente)
    assert items_verificados, "La sección de verificado no tiene ítems"
    assert items_pendientes, "La sección pendiente no tiene ítems"
    assert all(marcado for marcado, _ in items_verificados), (
        "Todo lo listado como verificado en local/CI-config debe ir marcado [x]"
    )
    assert not any(marcado for marcado, _ in items_pendientes), (
        "Ningún ítem pendiente de servicios pagos puede ir marcado [x]"
    )

    texto_verificado = "\n".join(item for _, item in items_verificados).lower()
    for clave in (
        "tests",
        "evals",
        "otel",
        "readme",
        "smoke local",
        "wizard",
        "despliegue",
        "workflow",
    ):
        assert clave in texto_verificado, f"Falta evidencia local verificada sobre {clave!r}"

    texto_pendiente = "\n".join(item for _, item in items_pendientes).lower()
    for clave in (
        "donweb",
        "dominio",
        "opencode console",
        "oc_sk_",
        "dns",
        "firewall",
        ".env.production",
        "donweb_host",
        "donweb_ssh_private_key",
        "deploy_enabled",
        "public_url",
        "deploy real",
        "smoke público",
        "url pública",
        "turno real",
        "voz",
        "readme",
        "portafolio",
    ):
        assert clave in texto_pendiente, f"Falta ítem pendiente sobre {clave!r}"


def test_env_ignorados_y_sin_secretos_en_archivos_versionados() -> None:
    lineas_gitignore = {linea.strip() for linea in _leer(GITIGNORE).splitlines()}
    assert ".env" in lineas_gitignore
    assert ".env.production" in lineas_gitignore

    git = shutil.which("git")
    if git is None or not (RAIZ / ".git").exists():
        pytest.skip("Sin git disponible no se puede comprobar el índice del repositorio")

    ignorados = subprocess.run(
        [git, "check-ignore", ".env", ".env.production"],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=30,
    )
    assert ignorados.returncode == 0, ignorados.stderr

    listado = subprocess.run(
        [git, "ls-files", "-z"],
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=30,
    )
    assert listado.returncode == 0, listado.stderr
    archivos = [archivo for archivo in listado.stdout.split("\0") if archivo]
    for prohibido in (".env", ".env.production", ".env.local"):
        assert prohibido not in archivos, f"{prohibido} no debe estar versionado"

    patrones = (
        re.compile(r"oc_sk_[A-Za-z0-9]{24,}"),
        re.compile(r"sk-[A-Za-z0-9]{32,}"),
        re.compile(r"ghp_[A-Za-z0-9]{30,}"),
        re.compile(r"github_pat_[A-Za-z0-9_]{30,}"),
        re.compile(r"-----BEGIN (?:OPENSSH|RSA|EC) PRIVATE KEY-----"),
    )
    for relativo in archivos:
        ruta = RAIZ / relativo
        if not ruta.is_file() or ruta.stat().st_size > 2_000_000:
            continue
        try:
            contenido = ruta.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for patron in patrones:
            assert not patron.search(contenido), f"Posible secreto versionado en {relativo}"


def test_readmes_enlazan_el_wizard_en_la_seccion_de_despliegue() -> None:
    for readme in (README_ES, README_EN):
        texto = _leer(readme)
        assert "scripts/wizard_activacion_vox.sh" in texto, f"{readme.name} no enlaza el wizard"
        assert "docs/deploy.md" in texto, f"{readme.name} no enlaza docs/deploy.md"
