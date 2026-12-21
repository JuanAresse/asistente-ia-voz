"""Comprobaciones de la documentación de portafolio (enlaces, entorno y assets)."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote

from app.config import Settings

RAIZ = Path(__file__).resolve().parents[2]
README = RAIZ / "README.md"

PATRON_ENLACE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
PATRON_VARIABLE = re.compile(r"(?m)^\s*#?\s*([A-Z][A-Z0-9_]*)\s*=")


def _markdown_documentados() -> list[Path]:
    documentos = [
        README,
        RAIZ / "GLOSSARY.md",
        *sorted((RAIZ / "docs").glob("*.md")),
        *sorted((RAIZ / "docs" / "adr").glob("*.md")),
        *sorted((RAIZ / "docs" / "demo").glob("*.md")),
    ]
    return [documento for documento in documentos if documento.exists()]


def _enlaces_relativos(texto: str) -> list[str]:
    enlaces: list[str] = []
    for coincidencia in PATRON_ENLACE.finditer(texto):
        destino = coincidencia.group(1).strip("<>")
        if destino.startswith(("http://", "https://", "mailto:", "#")):
            continue
        enlaces.append(destino)
    return enlaces


def _variables_documentadas(texto: str) -> set[str]:
    return {coincidencia.group(1) for coincidencia in PATRON_VARIABLE.finditer(texto)}


def test_readme_y_documentos_tienen_enlaces_relativos_validos() -> None:
    documentos = _markdown_documentados()
    assert README in documentos
    assert RAIZ / "docs" / "deploy.md" in documentos
    assert RAIZ / "docs" / "portafolio.md" in documentos
    assert RAIZ / "docs" / "demo" / "guion.md" in documentos

    for documento in documentos:
        texto = documento.read_text(encoding="utf-8")
        for destino in _enlaces_relativos(texto):
            ruta = unquote(destino.split("#", 1)[0].split("?", 1)[0])
            if ruta == "":
                continue
            objetivo = (documento.parent / ruta).resolve()
            assert objetivo.exists(), f"{documento.relative_to(RAIZ)}: enlace roto -> {destino}"


def test_readme_enlaza_glosario_spec_adrs_licencia_y_demo() -> None:
    texto = README.read_text(encoding="utf-8")
    objetivos = [
        "GLOSSARY.md",
        ".scratch/asistente-voz/spec.md",
        "LICENSE",
        "docs/deploy.md",
        "docs/portafolio.md",
        "docs/demo/guion.md",
        "docs/demo/vox-demo.mp4",
        "docs/demo/vox-demo-poster.png",
        "docs/demo/vox-demo.es.vtt",
    ]
    for objetivo in objetivos:
        assert objetivo in texto, f"README no enlaza {objetivo}"
        assert (RAIZ / objetivo).exists(), f"Falta el archivo {objetivo}"
    for adr in sorted((RAIZ / "docs" / "adr").glob("*.md")):
        assert adr.name in texto, f"README no enlaza el ADR {adr.name}"


def test_licencia_mit_presente_y_enlazada() -> None:
    licencia = RAIZ / "LICENSE"
    assert licencia.exists()
    contenido = licencia.read_text(encoding="utf-8")
    assert contenido.startswith("MIT License")
    assert "Juan Arese" in contenido
    assert "[MIT](LICENSE)" in README.read_text(encoding="utf-8")


def test_assets_del_video_de_muestra_presentes() -> None:
    demo = RAIZ / "docs" / "demo"
    video = demo / "vox-demo.mp4"
    poster = demo / "vox-demo-poster.png"
    vtt = demo / "vox-demo.es.vtt"
    srt = demo / "vox-demo.es.srt"
    for archivo in (video, poster, vtt, srt, demo / "portada.html", demo / "arquitectura.html"):
        assert archivo.exists(), f"Falta {archivo.relative_to(RAIZ)}"
        assert archivo.stat().st_size > 0
    assert video.stat().st_size > 100_000
    texto_vtt = vtt.read_text(encoding="utf-8")
    texto_srt = srt.read_text(encoding="utf-8")
    assert texto_vtt.startswith("WEBVTT")
    assert "-->" in texto_vtt
    assert "-->" in texto_srt
    assert "Clave" in texto_vtt and "Interrupción" in texto_vtt


def test_env_example_y_compose_cubren_la_configuracion_del_backend() -> None:
    texto_env = (RAIZ / ".env.example").read_text(encoding="utf-8")
    texto_compose = (RAIZ / "docker-compose.yml").read_text(encoding="utf-8")
    texto_readme = README.read_text(encoding="utf-8")
    documentadas = _variables_documentadas(texto_env)
    variables = {
        nombre.upper()
        for nombre in Settings.model_fields
        if nombre not in {"app_name", "app_version"}
    }
    faltan_env = sorted(variables - documentadas)
    assert faltan_env == [], f"Faltan en .env.example: {faltan_env}"
    faltan_compose = sorted(
        variable for variable in variables if re.search(rf"\b{variable}\b", texto_compose) is None
    )
    assert faltan_compose == [], f"Faltan en docker-compose.yml: {faltan_compose}"
    faltan_readme = sorted(variable for variable in documentadas if variable not in texto_readme)
    assert faltan_readme == [], f"Variables no documentadas en README: {faltan_readme}"
    assert "VITE_API_URL" in documentadas
    assert "VITE_WS_URL" in documentadas


def test_env_production_example_y_compose_prod_cubren_la_configuracion_del_backend() -> None:
    texto_env = (RAIZ / ".env.production.example").read_text(encoding="utf-8")
    texto_compose = (RAIZ / "docker-compose.prod.yml").read_text(encoding="utf-8")
    documentadas = _variables_documentadas(texto_env)
    variables = {
        nombre.upper()
        for nombre in Settings.model_fields
        if nombre not in {"app_name", "app_version"}
    }
    faltan_env = sorted(variables - documentadas)
    assert faltan_env == [], f"Faltan en .env.production.example: {faltan_env}"
    faltan_compose = sorted(
        variable for variable in variables if re.search(rf"\b{variable}\b", texto_compose) is None
    )
    assert faltan_compose == [], f"Faltan en docker-compose.prod.yml: {faltan_compose}"
    for requerida in ("DOMAIN", "POSTGRES_PASSWORD", "CORS_ORIGINS", "OPENAI_API_KEY"):
        assert requerida in documentadas, f"Falta {requerida} en .env.production.example"


def test_documentacion_refleja_bloqueo_de_activacion_publica() -> None:
    deploy = (RAIZ / "docs" / "deploy.md").read_text(encoding="utf-8")
    portafolio = (RAIZ / "docs" / "portafolio.md").read_text(encoding="utf-8")
    texto_readme = README.read_text(encoding="utf-8")
    assert "pendiente de activación" in texto_readme.lower()
    assert "pendiente de" in deploy.lower() and "credenciales" in deploy.lower()
    assert (
        "pendiente de activar" in portafolio.lower()
        or "pendiente de activación" in portafolio.lower()
    )
    assert "DEPLOY_ENABLED" in deploy
