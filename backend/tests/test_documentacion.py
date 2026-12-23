"""Comprobaciones de la documentación de portafolio (enlaces, entorno y assets)."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote

from app.config import Settings
from evals.resultados import RESULTADOS_DIR
from evals.tabla_resultados import (
    MARCADOR_FIN,
    MARCADOR_INICIO,
    TRAZA_EJEMPLO,
    generar_bloque,
    generar_tabla,
)

RAIZ = Path(__file__).resolve().parents[2]
README = RAIZ / "README.md"
README_EN = RAIZ / "README.en.md"
CONFIGURACION = RAIZ / "docs" / "configuracion.md"

PATRON_ENLACE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
PATRON_VARIABLE = re.compile(r"(?m)^\s*#?\s*([A-Z][A-Z0-9_]*)\s*=")
ADR_ESPERADOS = ("0001", "0002", "0003", "0004", "0005", "0006", "0007", "0008", "0009")


def _markdown_documentados() -> list[Path]:
    documentos = [
        README,
        README_EN,
        RAIZ / "GLOSSARY.md",
        *sorted((RAIZ / "docs").rglob("*.md")),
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


def _bloque_resultados(texto: str) -> str:
    inicio = texto.index(MARCADOR_INICIO)
    fin = texto.index(MARCADOR_FIN, inicio) + len(MARCADOR_FIN)
    return texto[inicio:fin]


def test_readme_y_documentos_tienen_enlaces_relativos_validos() -> None:
    documentos = _markdown_documentados()
    for esperado in (
        README,
        README_EN,
        RAIZ / "docs" / "deploy.md",
        RAIZ / "docs" / "portafolio.md",
        RAIZ / "docs" / "demo" / "guion.md",
        RAIZ / "docs" / "evaluacion-voz.md",
        RAIZ / "docs" / "funcionalidades.md",
        CONFIGURACION,
        RAIZ / "docs" / "observabilidad.md",
    ):
        assert esperado in documentos, f"Falta {esperado.relative_to(RAIZ)} en la validación"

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
        "docs/evaluacion-voz.md",
        "docs/observabilidad/traza-ejemplo.json",
        "docs/observabilidad/traza-ejemplo.png",
        "docs/configuracion.md",
        "docs/funcionalidades.md",
        "backend/evals/README.md",
    ]
    for objetivo in objetivos:
        assert objetivo in texto, f"README no enlaza {objetivo}"
        assert (RAIZ / objetivo).exists(), f"Falta el archivo {objetivo}"
    adrs = sorted((RAIZ / "docs" / "adr").glob("*.md"))
    for numero in ADR_ESPERADOS:
        assert any(adr.name.startswith(numero) for adr in adrs), f"Falta el ADR {numero}"
    for adr in adrs:
        assert adr.name in texto, f"README no enlaza el ADR {adr.name}"


def test_licencia_mit_presente_y_enlazada() -> None:
    licencia = RAIZ / "LICENSE"
    assert licencia.exists()
    contenido = licencia.read_text(encoding="utf-8")
    assert contenido.startswith("MIT License")
    assert "Juan Arese" in contenido
    assert "[MIT](LICENSE)" in README.read_text(encoding="utf-8")
    assert "[MIT](LICENSE)" in README_EN.read_text(encoding="utf-8")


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
    for readme in (README, README_EN):
        texto = readme.read_text(encoding="utf-8")
        for asset in (
            "docs/demo/vox-demo.mp4",
            "docs/demo/vox-demo-poster.png",
            "docs/demo/vox-demo.es.vtt",
        ):
            assert asset in texto, f"{readme.name} no enlaza {asset}"


def test_env_example_y_compose_cubren_la_configuracion_del_backend() -> None:
    texto_env = (RAIZ / ".env.example").read_text(encoding="utf-8")
    texto_compose = (RAIZ / "docker-compose.yml").read_text(encoding="utf-8")
    texto_configuracion = CONFIGURACION.read_text(encoding="utf-8")
    texto_readme = README.read_text(encoding="utf-8")
    texto_readme_en = README_EN.read_text(encoding="utf-8")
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
    faltan_configuracion = sorted(
        variable for variable in documentadas if variable not in texto_configuracion
    )
    assert faltan_configuracion == [], (
        f"Variables no documentadas en docs/configuracion.md: {faltan_configuracion}"
    )
    # El detalle de variables vive en docs/configuracion.md; ambos README lo enlazan.
    assert "docs/configuracion.md" in texto_readme
    assert "docs/configuracion.md" in texto_readme_en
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


def test_glosario_incluye_terminos_de_evaluacion_y_traza() -> None:
    glosario = (RAIZ / "GLOSSARY.md").read_text(encoding="utf-8")
    for termino in (
        "Evaluación de voz",
        "Escenario",
        "Proveedor falso",
        "Corrida determinista",
        "Corrida real",
        "Traza GenAI",
    ):
        assert termino in glosario, f"GLOSSARY.md no define {termino!r}"


def test_documentacion_refleja_bloqueo_de_activacion_publica() -> None:
    deploy = (RAIZ / "docs" / "deploy.md").read_text(encoding="utf-8")
    portafolio = (RAIZ / "docs" / "portafolio.md").read_text(encoding="utf-8")
    texto_readme = README.read_text(encoding="utf-8")
    texto_readme_en = README_EN.read_text(encoding="utf-8")
    assert "pendiente de activación" in texto_readme.lower()
    assert "DEPLOY_ENABLED" in texto_readme and "DEPLOY_ENABLED" in texto_readme_en
    assert "pending activation" in texto_readme_en.lower()
    assert "pendiente de" in deploy.lower() and "credenciales" in deploy.lower()
    assert (
        "pendiente de activar" in portafolio.lower()
        or "pendiente de activación" in portafolio.lower()
    )
    assert "DEPLOY_ENABLED" in deploy


def test_placeholder_demo_publica_sin_url_inventada() -> None:
    portafolio = (RAIZ / "docs" / "portafolio.md").read_text(encoding="utf-8")
    assert "DEMO_PUBLICA_PENDIENTE_DE_ACTIVAR" in portafolio
    for readme in (README, README_EN):
        texto = readme.read_text(encoding="utf-8")
        assert "DEMO_PUBLICA_PENDIENTE_DE_ACTIVAR" in texto
        assert "vox.tudominio.com" not in texto
        assert "pendiente de activación" in texto.lower() or "pending activation" in texto.lower()


def test_readmes_tienen_la_tabla_de_resultados_generada_desde_los_json() -> None:
    for ruta, idioma in ((README, "es"), (README_EN, "en")):
        texto = ruta.read_text(encoding="utf-8")
        esperado = generar_bloque(RESULTADOS_DIR, TRAZA_EJEMPLO, idioma=idioma)
        assert _bloque_resultados(texto) == esperado, (
            f"{ruta.name}: la tabla de resultados no coincide con la generada por "
            "`python -m evals tabla-resultados`"
        )
        tabla = generar_tabla(RESULTADOS_DIR, TRAZA_EJEMPLO, idioma=idioma)
        filas_datos = [linea for linea in tabla.splitlines() if linea.startswith("|")][2:]
        assert 4 <= len(filas_datos) <= 8, f"{ruta.name}: la tabla debe tener 4-8 filas"
        assert texto.count(MARCADOR_INICIO) == 1
        assert texto.count(MARCADOR_FIN) == 1
