"""Pruebas de trazabilidad del write-up (ES) y su resumen en inglés."""

from __future__ import annotations

import json
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[2]
WRITEUP = RAIZ / "docs" / "writeup-evals-voz.md"
README_ES = RAIZ / "README.md"
README_EN = RAIZ / "README.en.md"
RESULTADOS = RAIZ / "backend" / "evals" / "resultados"
TRAZA = RAIZ / "docs" / "observabilidad" / "traza-ejemplo.json"
SECCION_EN = "## Resumen en inglés (English summary)"
MARCA_PUBLICADO_ES = "Publicado en LinkedIn el 26/12/2026"
MARCA_PUBLICADO_EN = "Published on LinkedIn on 2026-12-26"

JSON_CITADOS = (
    "20261221-232706-tool_calling-fake.json",
    "20261222-001136-memoria-fake.json",
    "20261222-011407-interrupcion-fake.json",
    "20261222-020346-latencia-fake.json",
    "20261223-154537-tool_calling-opencode-go.json",
    "20261223-160435-memoria-opencode-go.json",
    "20261223-162527-latencia-opencode-go.json",
)
PATRON_PALABRA = r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+(?:['\-][A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+)*"


def _texto() -> str:
    assert WRITEUP.exists(), "Falta docs/writeup-evals-voz.md"
    return WRITEUP.read_text(encoding="utf-8")


def _parte_espanola(texto: str) -> str:
    assert SECCION_EN in texto, "Falta la sección del resumen en inglés"
    return texto.split(SECCION_EN, 1)[0]


def _resumen_ingles(texto: str) -> str:
    assert SECCION_EN in texto, "Falta la sección del resumen en inglés"
    return texto.split(SECCION_EN, 1)[1]


def _sin_markdown(texto: str) -> str:
    # El texto visible de un enlace cuenta; la URL de destino no es una palabra del artículo.
    sin_destinos = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", texto)
    return re.sub(r"[#*_`>]", " ", sin_destinos)


def _palabras_espacios(texto: str) -> int:
    return len(re.findall(r"\S+", _sin_markdown(texto)))


def _palabras_regex(texto: str) -> int:
    return len(re.findall(PATRON_PALABRA, _sin_markdown(texto)))


def _json(nombre: str) -> dict[str, Any]:
    datos: Any = json.loads((RESULTADOS / nombre).read_text(encoding="utf-8"))
    assert isinstance(datos, dict)
    return datos


def _pct_texto(valor: float) -> str:
    # Mismo redondeo half-up que evals.tablas y docs/evaluacion-voz.md.
    porcentaje = (Decimal(str(valor)) * Decimal(100)).quantize(
        Decimal("0.1"), rounding=ROUND_HALF_UP
    )
    return f"{porcentaje} %"


def _ic_textos_validos(ic: list[float]) -> set[str]:
    # El JSON guarda el IC a 4 decimales; el texto puede redondear con half-up (tablas)
    # o con el redondeo binario de Python (docs), que difieren en empates como 0.0185.
    half_up = f"[{_pct_texto(ic[0])[:-2]}, {_pct_texto(ic[1])[:-2]}]"
    binario = f"[{ic[0] * 100:.1f}, {ic[1] * 100:.1f}]"
    return {half_up, binario}


def _assert_ic(texto: str, ic: list[float]) -> None:
    validos = _ic_textos_validos(ic)
    assert any(valor in texto for valor in validos), f"IC {ic} no aparece como {validos}"


def test_writeup_titulo_publicado_y_extension_en_dos_idiomas() -> None:
    texto = _texto()
    assert texto.startswith("# Cómo medí barge-in y latencia en mi asistente de voz\n")
    assert MARCA_PUBLICADO_ES in texto
    assert "Borrador sin publicar" not in texto
    espanol = _parte_espanola(texto)
    ingles = _resumen_ingles(texto)
    assert MARCA_PUBLICADO_EN in ingles
    assert "unpublished draft" not in ingles.lower()
    for contar in (_palabras_espacios, _palabras_regex):
        assert 800 <= contar(espanol) <= 1200, f"ES fuera de rango ({contar(espanol)} palabras)"
        assert 150 <= contar(ingles) <= 250, f"EN fuera de rango ({contar(ingles)} palabras)"
    # El resumen inglés va al final, después del cuerpo en español.
    assert texto.index(SECCION_EN) > texto.index("## Hallazgos")


def test_writeup_enlaza_json_crudos_evaluacion_adrs_y_readme() -> None:
    texto = _texto()
    for nombre in JSON_CITADOS:
        assert nombre in texto, f"El write-up no cita {nombre}"
        assert (RESULTADOS / nombre).exists(), f"Falta el JSON citado {nombre}"
    for objetivo in (
        "evaluacion-voz.md",
        "../backend/evals/README.md",
        "adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md",
        "adr/0009-otel-genai-opt-in.md",
        "observabilidad/traza-ejemplo.json",
        "../README.md",
    ):
        assert objetivo in texto, f"El write-up no enlaza {objetivo}"
    for destino in re.findall(r"\]\(([^)\s]+)\)", texto):
        if destino.startswith(("http://", "https://", "#")):
            continue
        ruta = (WRITEUP.parent / destino.split("#", 1)[0]).resolve()
        assert ruta.exists(), f"Enlace roto en el write-up: {destino}"


def test_writeup_cifras_de_tool_calling_real_salen_del_json() -> None:
    texto = _texto()
    datos = _json("20261223-154537-tool_calling-opencode-go.json")
    resumen = datos["resumen"]
    assert datos["modo"] == "opencode-go"
    assert f"{resumen['aciertos']}/{resumen['n']}" in texto
    assert _pct_texto(resumen["exactitud"]) in texto
    _assert_ic(texto, resumen["ic95_wilson"])
    assert f"{resumen['aciertos_literal']}/{resumen['n']}" in texto
    assert _pct_texto(resumen["exactitud_literal"]) in texto
    _assert_ic(texto, resumen["ic95_wilson_literal"])
    assert str(resumen["costo_usd"]) in texto
    for categoria in ("argumentos_invalidos", "buscar_web_desactivada", "limite_iteraciones"):
        cat = datos["por_categoria"][categoria]
        assert cat["aciertos"] == 0, f"{categoria} ya no es 0 aciertos"
        assert f"{cat['aciertos']}/{cat['n']}" in texto
    assert datos["fecha"] in texto
    assert datos["commit"][:7] in texto
    assert f"N={resumen['n']}" in texto
    assert datos["configuracion"]["repeticiones"] == 2
    assert "2 repeticiones" in texto
    totales = datos["uso_proveedor"]["totales"]
    assert str(totales["llamadas_upstream"]) in texto
    upstream = [c for c in datos["uso_proveedor"]["por_llamada"] if c["upstream"]]
    assert len(upstream) == totales["llamadas_upstream"]
    assert all((c.get("usage_opencode") or {}).get("billing_source") == "go-plus" for c in upstream)
    assert "usage.opencode" in texto
    assert "billing_source: go-plus" in texto


def test_writeup_cifras_de_memoria_real_y_contadores_salen_del_json() -> None:
    texto = _texto()
    datos = _json("20261223-160435-memoria-opencode-go.json")
    resumen = datos["resumen"]
    assert datos["modo"] == "opencode-go"
    assert f"{resumen['aciertos']}/{resumen['n']}" in texto
    assert _pct_texto(resumen["exactitud"]) in texto
    _assert_ic(texto, resumen["ic95_wilson"])
    assert f"{resumen['aciertos_literal']}/{resumen['n']}" in texto
    assert _pct_texto(resumen["exactitud_literal"]) in texto
    _assert_ic(texto, resumen["ic95_wilson_literal"])
    assert str(resumen["costo_usd"]) in texto
    assert datos["contaminacion_perfiles"] == 0
    assert "0 contaminaciones entre Perfiles" in texto
    assert datos["duplicados_residuales"] == 3
    assert f"{datos['duplicados_residuales']} duplicados/contradicciones residuales" in texto
    casos_dup = [c for c in datos["casos"] if c.get("duplicados_residuales")]
    assert len(casos_dup) == datos["duplicados_residuales"]
    for caso in casos_dup:
        prefijo = "-".join(caso["id"].split("-")[:2])
        assert prefijo in texto, f"El write-up no cita el caso duplicado {prefijo}"
    assert datos["fecha"] in texto
    assert datos["commit"][:7] in texto
    assert f"N={resumen['n']}" in texto
    assert str(datos["uso_proveedor"]["totales"]["llamadas_upstream"]) in texto


def test_writeup_cifras_fake_salen_de_los_json() -> None:
    texto = _texto()
    memoria = _json("20261222-001136-memoria-fake.json")
    resumen_mem = memoria["resumen"]
    assert memoria["modo"] == "fake"
    assert f"{resumen_mem['aciertos']}/{resumen_mem['n']}" in texto
    assert memoria["contaminacion_perfiles"] == 0
    assert memoria["duplicados_residuales"] == 0
    assert memoria["fecha"] in texto
    assert memoria["commit"][:7] in texto
    assert f"N={resumen_mem['n']}" in texto

    tracer = _json("20261221-232706-tool_calling-fake.json")
    assert tracer["banco"]["n"] == 3
    assert "tracer bullet inicial" in texto


def test_writeup_cifras_de_interrupcion_salen_del_json() -> None:
    texto = _texto()
    datos = _json("20261222-011407-interrupcion-fake.json")
    resumen = datos["resumen"]
    assert datos["modo"] == "fake"
    assert f"{resumen['passed']}/{resumen['n']}" in texto
    vad = resumen["vad"]
    assert vad["falsos_positivos"] == 0
    assert "FP VAD 0" in texto
    assert vad["falsos_negativos_documentados"] == 1
    assert "FN 1 documentado" in texto
    assert vad["activaciones_voz_valida_detectadas"] == vad["activaciones_voz_valida_esperadas"]
    interrupcion = resumen["interrupcion"]
    assert interrupcion["audio_detenido"] == interrupcion["interrupciones_con_audio_sonando"]
    assert interrupcion["persistidas_interrumpido"] == interrupcion["n"]
    assert interrupcion["contexto_conservado"] == interrupcion["n"]
    assert (
        f"{interrupcion['audio_detenido']}/{interrupcion['interrupciones_con_audio_sonando']}"
        in texto
    )
    assert f"{interrupcion['persistidas_interrumpido']}/{interrupcion['n']}" in texto
    assert f"{interrupcion['contexto_conservado']}/{interrupcion['n']}" in texto
    tiempos = resumen["tiempos_ms"]
    for clave in (
        "deteccion_inicio_ms",
        "envio_fin_voz_ms",
        "interrupcion_inicio_voz_a_parada_cliente_ms",
    ):
        metric = tiempos[clave]
        assert f"{metric['p50']:.1f} ms" in texto
    voz_corta = next(e for e in datos["escenarios"] if e["categoria"] == "voz_corta")
    assert "170 ms" in voz_corta["enunciado"] and "250 ms" in voz_corta["enunciado"]
    assert "170 ms" in texto and "250 ms" in texto
    assert datos["fecha"] in texto
    assert datos["commit"][:7] in texto
    assert f"N={resumen['n']}" in texto


def test_writeup_cifras_de_latencia_costo_y_trazas_salen_de_los_json() -> None:
    texto = _texto()
    latencia = _json("20261222-020346-latencia-fake.json")
    resumen = latencia["resumen"]
    assert latencia["modo"] == "fake"
    assert latencia["configuracion"]["repeticiones"] == 20
    assert latencia["banco"]["n"] == 6
    assert resumen["n"] == 120
    assert f"N={resumen['n']}" in texto
    assert resumen["primer_audio_ms"]["n"] == 100
    assert f"{resumen['primer_audio_ms']['p50']:.1f} ms" in texto
    assert f"{resumen['primer_audio_ms']['p95']:.1f} ms" in texto
    assert "N=100 de 120" in texto
    assert resumen["costo_usd"] is None
    assert "«no disponible»" in texto
    assert latencia["fecha"] in texto
    assert latencia["commit"][:7] in texto

    real = _json("20261223-162527-latencia-opencode-go.json")
    resumen_real = real["resumen"]
    assert real["modo"] == "opencode-go"
    assert real["fecha"] in texto
    assert real["commit"][:7] in texto
    assert real["configuracion"]["repeticiones"] == 5
    assert real["banco"]["n"] == 6
    assert resumen_real["n"] == 30
    assert "N=30 (6 escenarios \u00d7 5 repeticiones)" in texto
    assert f"{resumen_real['aciertos']}/{resumen_real['n']}" in texto
    assert f"{resumen_real['aciertos_literal']}/{resumen_real['n']}" in texto
    assert _pct_texto(resumen_real["tasa_error"]) in texto
    _assert_ic(texto, resumen_real["tasa_error_ic95_wilson"])
    primer_audio = resumen_real["primer_audio_ms"]
    assert primer_audio["n"] == 25
    assert f"{primer_audio['p50']:.1f} ms" in texto
    assert f"{primer_audio['p95']:.1f} ms" in texto
    assert "N=25 de 30" in texto
    etapas = resumen_real["etapas_ms"]
    for clave in ("stt_ms", "contexto_ms", "primer_delta_ms", "tts_ms", "total_ms"):
        bloque = etapas[clave]
        assert f"{bloque['p50']:.1f} / {bloque['p95']:.1f}" in texto
    assert str(resumen_real["costo_usd"]) in texto
    totales_real = real["uso_proveedor"]["totales"]
    assert str(totales_real["list_cost_usd"]) in texto
    assert totales_real["billing_source"] == "go-plus"
    assert "usage.opencode.list_cost" in texto
    assert "go-plus" in texto
    upstream = [c for c in real["uso_proveedor"]["por_llamada"] if c["upstream"]]
    assert len(upstream) == totales_real["llamadas_upstream"]
    assert all((c.get("usage_opencode") or {}).get("billing_source") == "go-plus" for c in upstream)
    varias = real["por_escenario"]["varias_frases_tts"]
    lento = f"{varias['primer_audio_ms']['p95'] / 1000:.1f} s"
    assert lento == "39.1 s"
    assert lento in texto and "varias_frases_tts" in texto
    assert "N=5 por escenario" in texto and "p95 ≈ máximo" in texto
    interrumpidos = [c for c in real["casos"] if c["categoria"] == "interrumpido"]
    assert interrumpidos and all(c["cancel_enviado"] for c in interrumpidos)
    assert "interrumpido" in texto and "cancel" in texto
    fallidos = [c for c in real["casos"] if c["categoria"] == "fallido"]
    assert fallidos and all(c["estado"] == "fallido" for c in fallidos)
    assert "`fallido` inyectado por el puente" in texto

    tool_calling = _json("20261223-154537-tool_calling-opencode-go.json")
    memoria = _json("20261223-160435-memoria-opencode-go.json")
    total = (
        Decimal(str(tool_calling["resumen"]["costo_usd"]))
        + Decimal(str(memoria["resumen"]["costo_usd"]))
        + Decimal(str(totales_real["list_cost_usd"]))
    )
    assert total == Decimal("0.13103231")
    assert str(total) in texto
    for parcial in ("0.0603893", "0.05018211", "0.0204609"):
        assert parcial in texto
    assert "La corrida real de latencia con OpenCode Go está pendiente" not in texto
    assert "se publicará en [docs/evaluacion-voz.md]" not in texto

    traza: Any = json.loads(TRAZA.read_text(encoding="utf-8"))
    spans = [
        span
        for recurso in traza.get("resourceSpans", [])
        for scope in recurso.get("scopeSpans", [])
        for span in scope.get("spans", [])
    ]
    assert len(spans) == 14
    assert "14 spans" in texto
    nombres = {span["name"] for span in spans}
    assert any(nombre.startswith("invoke_agent") for nombre in nombres)
    assert any(nombre.startswith("execute_tool") for nombre in nombres)
    assert {"search_memory", "vox.memory.extract"} <= nombres
    operaciones = {
        atributo["value"].get("stringValue")
        for span in spans
        for atributo in span.get("attributes", [])
        if atributo.get("key") == "gen_ai.operation.name"
    }
    assert {"invoke_agent", "chat", "execute_tool", "embeddings", "search_memory"} <= operaciones
    for token in (
        "invoke_agent Vox",
        "gen_ai.client.inference",
        "execute_tool",
        "search_memory",
        "vox.memory.extract",
        "gen_ai.client.embeddings",
    ):
        assert token in texto


def test_readmes_enlazan_el_writeup_como_publicado() -> None:
    espanol = README_ES.read_text(encoding="utf-8")
    ingles = README_EN.read_text(encoding="utf-8")
    assert "docs/writeup-evals-voz.md" in espanol
    assert "Write-up (publicado en LinkedIn el 26/12/2026)" in espanol
    assert "docs/writeup-evals-voz.md" in ingles
    assert "Write-up (published on LinkedIn on 2026-12-26)" in ingles
    texto = _texto()
    assert MARCA_PUBLICADO_ES in texto
    assert MARCA_PUBLICADO_EN in _resumen_ingles(texto)
    assert "borrador sin publicar" not in texto.lower()
    assert "nada se anuncia aún" not in texto.lower()


def test_readmes_registran_decision_de_audio_real() -> None:
    espanol = README_ES.read_text(encoding="utf-8")
    ingles = README_EN.read_text(encoding="utf-8")
    assert "el propietario decidió no hacer la corrida por ahora" in espanol
    assert "the owner decided not to run them for now on 2026-12-26" in ingles
