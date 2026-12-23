"""Pruebas de trazabilidad del borrador de write-up (ES) y su resumen en inglés."""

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
EVALUACION = RAIZ / "docs" / "evaluacion-voz.md"
SECCION_EN = "## Resumen en inglés (English summary)"

JSON_CITADOS = (
    "20261221-232706-tool_calling-fake.json",
    "20261222-001136-memoria-fake.json",
    "20261222-002011-tool_calling-fake.json",
    "20261222-011407-interrupcion-fake.json",
    "20261222-020346-latencia-fake.json",
    "20261223-154537-tool_calling-opencode-go.json",
    "20261223-160435-memoria-opencode-go.json",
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


def test_writeup_titulo_borrador_y_extension_en_dos_idiomas() -> None:
    texto = _texto()
    assert texto.startswith("# Cómo medí barge-in y latencia en mi asistente de voz\n")
    assert "Borrador sin publicar" in texto
    espanol = _parte_espanola(texto)
    ingles = _resumen_ingles(texto)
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
    tool_calling = _json("20261222-002011-tool_calling-fake.json")
    resumen_tc = tool_calling["resumen"]
    assert tool_calling["modo"] == "fake"
    assert f"{resumen_tc['aciertos']}/{resumen_tc['n']}" in texto
    assert _pct_texto(resumen_tc["exactitud"]) in texto
    _assert_ic(texto, resumen_tc["ic95_wilson"])
    assert tool_calling["fecha"] in texto
    assert tool_calling["commit"][:7] in texto
    assert f"N={resumen_tc['n']}" in texto

    memoria = _json("20261222-001136-memoria-fake.json")
    resumen_mem = memoria["resumen"]
    assert memoria["modo"] == "fake"
    assert f"{resumen_mem['aciertos']}/{resumen_mem['n']}" in texto
    assert _pct_texto(resumen_mem["exactitud"]) in texto
    _assert_ic(texto, resumen_mem["ic95_wilson"])
    assert memoria["contaminacion_perfiles"] == 0
    assert memoria["duplicados_residuales"] == 0
    assert memoria["fecha"] in texto
    assert memoria["commit"][:7] in texto
    assert f"N={resumen_mem['n']}" in texto

    tracer = _json("20261221-232706-tool_calling-fake.json")
    assert tracer["banco"]["n"] == 3
    assert "tracer bullet inicial de 3 casos" in texto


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
    assert f"{tiempos['deteccion_inicio_ms']['p95']:.1f} ms" in texto
    assert f"{tiempos['envio_fin_voz_ms']['p95']:.1f} ms" in texto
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
    assert "100 Turnos medidos" in texto
    assert _pct_texto(resumen["tasa_error"]) in texto
    _assert_ic(texto, resumen["tasa_error_ic95_wilson"])
    assert resumen["costo_usd"] is None
    assert "«no disponible»" in texto
    assert latencia["fecha"] in texto
    assert latencia["commit"][:7] in texto
    # La corrida real de latencia se anuncia como pendiente, sin cifras simuladas.
    assert "latencia" in texto and EVALUACION.exists()
    assert "pendiente" in texto
    assert "backend/evals/resultados/" in texto

    tool_calling = _json("20261223-154537-tool_calling-opencode-go.json")
    memoria = _json("20261223-160435-memoria-opencode-go.json")
    total = round(tool_calling["resumen"]["costo_usd"] + memoria["resumen"]["costo_usd"], 6)
    assert total == 0.110571
    assert str(total) in texto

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


def test_readmes_enlazan_el_writeup_como_borrador_sin_publicar() -> None:
    espanol = README_ES.read_text(encoding="utf-8")
    ingles = README_EN.read_text(encoding="utf-8")
    assert "docs/writeup-evals-voz.md" in espanol
    assert "Write-up (borrador, sin publicar)" in espanol
    assert "docs/writeup-evals-voz.md" in ingles
    assert "Write-up draft (unpublished)" in ingles
    texto = _texto().lower()
    assert "borrador sin publicar" in texto
    assert "nada se anuncia aún" in texto
