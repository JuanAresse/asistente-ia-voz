"""Tabla de resultados de README.md y README.en.md generada desde los JSON crudos.

Todas las cifras de la tabla salen de los resultados versionados de
``evals/resultados/`` (la corrida más reciente por banco y modo) y del JSON de la
traza OTel de ejemplo. El texto de métricas y condiciones es una plantilla fija
en español e inglés. ``python -m evals tabla-resultados`` escribe el bloque entre
los marcadores de ambos README y ``--verificar`` falla si quedan desincronizados.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from evals.reporte import seleccionar_resultados
from evals.resultados import RESULTADOS_DIR

RAIZ_REPO = Path(__file__).resolve().parents[2]
README_ES = RAIZ_REPO / "README.md"
README_EN = RAIZ_REPO / "README.en.md"
TRAZA_EJEMPLO = RAIZ_REPO / "docs" / "observabilidad" / "traza-ejemplo.json"
MARCADOR_INICIO = "<!-- resultados:inicio -->"
MARCADOR_FIN = "<!-- resultados:fin -->"

_TEXTOS: dict[str, dict[str, str]] = {
    "es": {
        "col_metrica": "Métrica",
        "col_resultado": "Resultado",
        "col_n": "N",
        "col_condiciones": "Modo y condiciones",
        "metrica_tool": "Tool calling",
        "metrica_memoria": "Memoria",
        "metrica_interrupcion": "Interrupción / VAD",
        "metrica_primer_audio": "Primer audio p50 / p95",
        "metrica_costo": "Costo por Turno",
        "metrica_tasa_error": "Tasa de error",
        "metrica_traza": "Traza OTel",
        "cond_tool": (
            "fake: verifica arnés, contrato y grader, no la calidad de un modelo; real: chat + "
            "embeddings reales, audio simulado"
        ),
        "cond_memoria": (
            "fake: PostgreSQL + pgvector y prompt del Proveedor falso, no la calidad de un "
            "modelo; real: chat + embeddings reales, audio simulado"
        ),
        "cond_interrupcion": (
            "fake: Chromium headless con Silero VAD y WAV etiquetados; N chico (con N<5, p95 = "
            "máximo observado)"
        ),
        "cond_primer_audio": (
            "fake: overhead propio sin red ni modelo; real: incluye red y modelo, audio "
            "simulado; p50/p95 nearest-rank"
        ),
        "cond_costo": (
            "solo con uso reportado y tabla de precios versionada; no se estiman tarifas; los "
            "modelos falsos no tienen tarifa"
        ),
        "cond_tasa_error": (
            "Turnos fallidos / intentos con IC 95 % Wilson; incluye el escenario `fallido` "
            "inyectado por diseño"
        ),
        "cond_traza": (
            "opt-in y no-op por defecto; ejemplo sanitizado de un Turno con Proveedor falso, "
            "sin contenido"
        ),
        "pendiente_go": "pendiente de clave OpenCode Go",
        "sin_resultado": "sin resultado versionado",
        "sin_traza": "sin traza de ejemplo",
        "no_disponible": "no disponible",
        "sin_tarifa": "modelos falsos sin tarifa verificada",
        "sin_precio": "sin uso o precio verificado",
        "pasos": "pasos",
        "literal": "literal",
        "contaminacion": "contaminación",
        "duplicados": "duplicados",
        "doc": "doc.",
        "audio_detenido": "audio detenido",
        "persistido": "persistido",
        "contexto": "contexto conservado",
        "turnos": "Turnos",
        "turno": "Turno",
        "fallidos": "Turnos fallidos",
        "spans": "spans",
        "de": "de",
    },
    "en": {
        "col_metrica": "Metric",
        "col_resultado": "Result",
        "col_n": "N",
        "col_condiciones": "Mode and conditions",
        "metrica_tool": "Tool calling",
        "metrica_memoria": "Memory",
        "metrica_interrupcion": "Interruption / VAD",
        "metrica_primer_audio": "Time to first audio p50 / p95",
        "metrica_costo": "Cost per Turn",
        "metrica_tasa_error": "Error rate",
        "metrica_traza": "OTel trace",
        "cond_tool": (
            "fake: checks harness, contract and grader, not model quality; real: real chat + "
            "embeddings, simulated audio"
        ),
        "cond_memoria": (
            "fake: PostgreSQL + pgvector and fake-provider prompt, not model quality; real: "
            "real chat + embeddings, simulated audio"
        ),
        "cond_interrupcion": (
            "fake: headless Chromium with Silero VAD and labelled WAVs; small N (with N<5, "
            "p95 = observed max)"
        ),
        "cond_primer_audio": (
            "fake: in-process overhead without network or model; real: includes network and "
            "model, simulated audio; nearest-rank p50/p95"
        ),
        "cond_costo": (
            "only with reported usage and a versioned price table; tariffs are not estimated; "
            "fake models have no tariff"
        ),
        "cond_tasa_error": (
            "failed Turns / attempts with Wilson 95 % CI; includes the `fallido` scenario "
            "injected by design"
        ),
        "cond_traza": (
            "opt-in and no-op by default; sanitized example of one Turn with fake provider, "
            "no content"
        ),
        "pendiente_go": "pending OpenCode Go key",
        "sin_resultado": "no versioned result",
        "sin_traza": "no example trace",
        "no_disponible": "not available",
        "sin_tarifa": "fake models have no verified tariff",
        "sin_precio": "no verified usage or price",
        "pasos": "steps",
        "literal": "literal",
        "contaminacion": "cross-profile contamination",
        "duplicados": "duplicates",
        "doc": "documented",
        "audio_detenido": "audio stopped",
        "persistido": "persisted interrupted",
        "contexto": "context kept",
        "turnos": "Turns",
        "turno": "Turn",
        "fallidos": "failed Turns",
        "spans": "spans",
        "de": "of",
    },
}


@dataclass(frozen=True)
class _Modo:
    modo: str
    resultado: str
    n: str | None
    modelo: str | None = None


def _v(valor: object) -> str:
    if valor is None:
        return "—"
    if isinstance(valor, bool):
        return "true" if valor else "false"
    return str(valor)


def _entero(valor: object) -> int | None:
    if isinstance(valor, int) and not isinstance(valor, bool):
        return valor
    return None


def _numero(valor: object) -> float | None:
    if isinstance(valor, int | float) and not isinstance(valor, bool):
        return float(valor)
    return None


def _pct_num(valor: object) -> str | None:
    if isinstance(valor, int | float) and not isinstance(valor, bool):
        porcentaje = (Decimal(str(valor)) * Decimal(100)).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
        return f"{porcentaje}"
    return None


def _pct(valor: object) -> str:
    numero = _pct_num(valor)
    return "—" if numero is None else f"{numero} %"


def _ic_texto(ic: object) -> str:
    if isinstance(ic, list) and len(ic) == 2:
        inferior = _pct_num(ic[0])
        superior = _pct_num(ic[1])
        if inferior is not None and superior is not None:
            return f"[{inferior}, {superior}]"
    return "—"


def _ms(bloque: object, campo: str) -> str | None:
    if isinstance(bloque, Mapping):
        valor = _numero(bloque.get(campo))
        if valor is not None:
            return f"{valor:.1f}"
    return None


def _stats(resultado: Mapping[str, Any]) -> Mapping[str, Any]:
    resumen = resultado.get("resumen")
    return resumen if isinstance(resumen, Mapping) else {}


def _modelo_chat(resultado: Mapping[str, Any]) -> str | None:
    modelos = resultado.get("modelos")
    if isinstance(modelos, Mapping):
        chat = modelos.get("chat")
        if isinstance(chat, str) and chat.strip() and chat.strip() != "fake-model":
            return chat.strip()
    return None


def _n_de_stats(resultado: Mapping[str, Any]) -> str | None:
    n = _entero(_stats(resultado).get("n"))
    return _v(n) if n is not None else None


def _prefijo_modo(item: _Modo) -> str:
    if item.modelo:
        return f"{item.modo} ({item.modelo})"
    return item.modo


def _render_resultado(modos: Sequence[_Modo]) -> str:
    return "<br>".join(f"{_prefijo_modo(item)}: {item.resultado}" for item in modos)


def _render_n(modos: Sequence[_Modo]) -> str:
    partes = [f"{item.n} ({item.modo})" for item in modos if item.n]
    return " · ".join(partes) if partes else "—"


def _fila(metrica: str, modos: Sequence[_Modo], condiciones: str) -> str:
    celdas = [metrica, _render_resultado(modos), _render_n(modos), condiciones]
    return "| " + " | ".join(celdas) + " |"


def _resultado_exactitud(
    resultado: Mapping[str, Any], textos: Mapping[str, str], *, con_pasos: bool
) -> str:
    stats = _stats(resultado)
    n = _entero(stats.get("n")) or 0
    aciertos = _entero(stats.get("aciertos")) or 0
    partes = [f"{aciertos}/{n}"]
    exactitud = _pct(stats.get("exactitud"))
    ic = _ic_texto(stats.get("ic95_wilson"))
    partes.append(f"{exactitud} {ic}" if ic != "—" else exactitud)
    if con_pasos:
        pasos = _numero(stats.get("pasos_medios"))
        if pasos is not None:
            partes.append(f"{pasos:.2f} {textos['pasos']}")
    else:
        contaminacion = _entero(resultado.get("contaminacion_perfiles"))
        duplicados = _entero(resultado.get("duplicados_residuales"))
        if contaminacion is not None:
            partes.append(f"{textos['contaminacion']} {contaminacion}")
        if duplicados is not None:
            partes.append(f"{textos['duplicados']} {duplicados}")
    literal = _entero(stats.get("aciertos_literal"))
    if literal is not None:
        partes.append(f"{textos['literal']} {literal}/{n}")
    return " · ".join(partes)


def _fila_tool_calling(
    seleccion: Mapping[tuple[str, str], dict[str, Any]], textos: Mapping[str, str]
) -> str:
    modos: list[_Modo] = []
    fake = seleccion.get(("tool_calling", "fake"))
    if fake is None:
        modos.append(_Modo("fake", textos["sin_resultado"], None))
    else:
        modos.append(
            _Modo(
                "fake",
                _resultado_exactitud(fake, textos, con_pasos=True),
                _n_de_stats(fake),
            )
        )
    for modo in ("opencode-go", "opencode-console"):
        real = seleccion.get(("tool_calling", modo))
        if real is None:
            if modo == "opencode-go":
                modos.append(_Modo(modo, textos["pendiente_go"], None))
            continue
        modos.append(
            _Modo(
                modo,
                _resultado_exactitud(real, textos, con_pasos=True),
                _n_de_stats(real),
                _modelo_chat(real),
            )
        )
    return _fila(textos["metrica_tool"], modos, textos["cond_tool"])


def _fila_memoria(
    seleccion: Mapping[tuple[str, str], dict[str, Any]], textos: Mapping[str, str]
) -> str:
    modos: list[_Modo] = []
    fake = seleccion.get(("memoria", "fake"))
    if fake is None:
        modos.append(_Modo("fake", textos["sin_resultado"], None))
    else:
        modos.append(
            _Modo(
                "fake",
                _resultado_exactitud(fake, textos, con_pasos=False),
                _n_de_stats(fake),
            )
        )
    for modo in ("opencode-go", "opencode-console"):
        real = seleccion.get(("memoria", modo))
        if real is None:
            if modo == "opencode-go":
                modos.append(_Modo(modo, textos["pendiente_go"], None))
            continue
        modos.append(
            _Modo(
                modo,
                _resultado_exactitud(real, textos, con_pasos=False),
                _n_de_stats(real),
                _modelo_chat(real),
            )
        )
    return _fila(textos["metrica_memoria"], modos, textos["cond_memoria"])


def _resultado_interrupcion(resultado: Mapping[str, Any], textos: Mapping[str, str]) -> str:
    stats = _stats(resultado)
    n = _entero(stats.get("n")) or 0
    passed = _entero(stats.get("passed")) or 0
    vad = stats.get("vad")
    datos_vad: Mapping[str, Any] = vad if isinstance(vad, Mapping) else {}
    interrupcion = stats.get("interrupcion")
    datos_inter: Mapping[str, Any] = interrupcion if isinstance(interrupcion, Mapping) else {}
    fn = _entero(datos_vad.get("falsos_negativos")) or 0
    fn_doc = _entero(datos_vad.get("falsos_negativos_documentados")) or 0
    celda_fn = f"{fn} ({fn_doc} {textos['doc']})" if fn_doc > 0 else str(fn)
    partes = [
        f"{passed}/{n} OK",
        f"FP {_v(datos_vad.get('falsos_positivos', 0))}",
        f"FN {celda_fn}",
        (
            f"{textos['audio_detenido']} {_v(datos_inter.get('audio_detenido', 0))}/"
            f"{_v(datos_inter.get('interrupciones_con_audio_sonando', 0))}"
        ),
        (
            f"{textos['persistido']} {_v(datos_inter.get('persistidas_interrumpido', 0))}/"
            f"{_v(datos_inter.get('n', 0))}"
        ),
        (
            f"{textos['contexto']} {_v(datos_inter.get('contexto_conservado', 0))}/"
            f"{_v(datos_inter.get('n', 0))}"
        ),
    ]
    return " · ".join(partes)


def _fila_interrupcion(
    seleccion: Mapping[tuple[str, str], dict[str, Any]], textos: Mapping[str, str]
) -> str:
    modos: list[_Modo] = []
    for modo in ("fake", "opencode-go", "opencode-console"):
        resultado = seleccion.get(("interrupcion", modo))
        if resultado is None:
            continue
        modos.append(
            _Modo(
                modo,
                _resultado_interrupcion(resultado, textos),
                _n_de_stats(resultado),
                _modelo_chat(resultado) if modo != "fake" else None,
            )
        )
    if not modos:
        modos.append(_Modo("fake", textos["sin_resultado"], None))
    return _fila(textos["metrica_interrupcion"], modos, textos["cond_interrupcion"])


def _resultado_primer_audio(resultado: Mapping[str, Any], textos: Mapping[str, str]) -> str:
    stats = _stats(resultado)
    bloque = stats.get("primer_audio_ms")
    p50 = _ms(bloque, "p50")
    p95 = _ms(bloque, "p95")
    if p50 is None or p95 is None:
        return textos["no_disponible"]
    return f"{p50} / {p95} ms"


def _n_primer_audio(resultado: Mapping[str, Any], textos: Mapping[str, str]) -> str | None:
    stats = _stats(resultado)
    bloque = stats.get("primer_audio_ms")
    n_audio = _entero(bloque.get("n")) if isinstance(bloque, Mapping) else None
    if n_audio is None:
        return None
    n_total = _entero(stats.get("n"))
    if n_total is not None and n_total != n_audio:
        return f"{n_audio} {textos['de']} {n_total} {textos['turnos']}"
    return str(n_audio)


def _resultado_costo(resultado: Mapping[str, Any], textos: Mapping[str, str], modo: str) -> str:
    stats = _stats(resultado)
    medio = _numero(stats.get("costo_medio_usd"))
    if medio is None:
        total = _numero(stats.get("costo_usd"))
        n = _entero(stats.get("n"))
        if total is not None and n:
            medio = total / n
    if medio is not None:
        return f"{medio:.6f} USD"
    if modo == "fake":
        return f"{textos['no_disponible']} ({textos['sin_tarifa']})"
    return f"{textos['no_disponible']} ({textos['sin_precio']})"


def _resultado_tasa_error(resultado: Mapping[str, Any], textos: Mapping[str, str]) -> str:
    stats = _stats(resultado)
    tasa = _pct(stats.get("tasa_error"))
    ic = _ic_texto(stats.get("tasa_error_ic95_wilson"))
    base = f"{tasa} {ic}" if ic != "—" else tasa
    fallidos = _entero(stats.get("fallidos"))
    intentos = _entero(stats.get("intentos"))
    if intentos is None:
        intentos = _entero(stats.get("n"))
    if fallidos is not None and intentos is not None:
        base += f" ({fallidos}/{intentos} {textos['fallidos']})"
    return base


def _modos_latencia(
    seleccion: Mapping[tuple[str, str], dict[str, Any]],
    textos: Mapping[str, str],
    resultado_fn: Any,
    n_fn: Any,
) -> list[_Modo]:
    modos: list[_Modo] = []
    for modo in ("fake", "opencode-go", "opencode-console"):
        resultado = seleccion.get(("latencia", modo))
        if resultado is None:
            if modo == "fake":
                modos.append(_Modo(modo, textos["sin_resultado"], None))
            elif modo == "opencode-go":
                modos.append(_Modo(modo, textos["pendiente_go"], None))
            continue
        modos.append(
            _Modo(
                modo,
                resultado_fn(resultado, textos, modo),
                n_fn(resultado),
                _modelo_chat(resultado) if modo != "fake" else None,
            )
        )
    return modos


def _n_latencia(resultado: Mapping[str, Any]) -> str | None:
    stats = _stats(resultado)
    intentos = _entero(stats.get("intentos"))
    if intentos is None:
        intentos = _entero(stats.get("n"))
    return _v(intentos) if intentos is not None else None


def _fila_primer_audio(
    seleccion: Mapping[tuple[str, str], dict[str, Any]], textos: Mapping[str, str]
) -> str:
    def _resultado(resultado: Mapping[str, Any], textos_: Mapping[str, str], _modo: str) -> str:
        return _resultado_primer_audio(resultado, textos_)

    modos = _modos_latencia(
        seleccion,
        textos,
        _resultado,
        lambda resultado: _n_primer_audio(resultado, textos),
    )
    return _fila(textos["metrica_primer_audio"], modos, textos["cond_primer_audio"])


def _fila_costo(
    seleccion: Mapping[tuple[str, str], dict[str, Any]], textos: Mapping[str, str]
) -> str:
    modos = _modos_latencia(seleccion, textos, _resultado_costo, _n_latencia)
    return _fila(textos["metrica_costo"], modos, textos["cond_costo"])


def _fila_tasa_error(
    seleccion: Mapping[tuple[str, str], dict[str, Any]], textos: Mapping[str, str]
) -> str:
    def _resultado(resultado: Mapping[str, Any], textos_: Mapping[str, str], _modo: str) -> str:
        return _resultado_tasa_error(resultado, textos_)

    modos = _modos_latencia(seleccion, textos, _resultado, _n_latencia)
    return _fila(textos["metrica_tasa_error"], modos, textos["cond_tasa_error"])


def _leer_traza(traza_path: Path) -> tuple[int, str] | None:
    try:
        datos: Any = json.loads(traza_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(datos, Mapping):
        return None
    resource_spans = datos.get("resourceSpans")
    if not isinstance(resource_spans, list):
        return None
    spans: list[Mapping[str, Any]] = []
    for resource_span in resource_spans:
        if not isinstance(resource_span, Mapping):
            continue
        scope_spans = resource_span.get("scopeSpans")
        if not isinstance(scope_spans, list):
            continue
        for scope_span in scope_spans:
            if not isinstance(scope_span, Mapping):
                continue
            lista = scope_span.get("spans")
            if isinstance(lista, list):
                spans.extend(span for span in lista if isinstance(span, Mapping))
    if not spans:
        return None
    raiz = next(
        (str(span.get("name", "")) for span in spans if not span.get("parentSpanId")),
        str(spans[0].get("name", "")),
    )
    return len(spans), raiz


def _fila_traza(traza_path: Path, textos: Mapping[str, str]) -> str:
    datos = _leer_traza(traza_path)
    if datos is None:
        resultado = textos["sin_traza"]
        n = "—"
    else:
        cantidad, raiz = datos
        resultado = f"{cantidad} {textos['spans']}"
        if raiz:
            resultado += f" · {raiz}"
        n = f"1 {textos['turno']}"
    celdas = [textos["metrica_traza"], resultado, n, textos["cond_traza"]]
    return "| " + " | ".join(celdas) + " |"


def generar_tabla(
    resultados_dir: Path = RESULTADOS_DIR,
    traza_path: Path = TRAZA_EJEMPLO,
    *,
    idioma: str = "es",
) -> str:
    """Genera la tabla Markdown de resultados en ``es`` o ``en`` desde los JSON crudos."""
    if idioma not in _TEXTOS:
        raise ValueError(f"idioma no soportado: {idioma!r} (usar 'es' o 'en')")
    textos = _TEXTOS[idioma]
    seleccion = seleccionar_resultados(resultados_dir)
    encabezado = (
        f"| {textos['col_metrica']} | {textos['col_resultado']} | {textos['col_n']} | "
        f"{textos['col_condiciones']} |"
    )
    filas = [
        encabezado,
        "|---|---|---|---|",
        _fila_tool_calling(seleccion, textos),
        _fila_memoria(seleccion, textos),
        _fila_interrupcion(seleccion, textos),
        _fila_primer_audio(seleccion, textos),
        _fila_costo(seleccion, textos),
        _fila_tasa_error(seleccion, textos),
        _fila_traza(traza_path, textos),
    ]
    return "\n".join(filas)


def generar_bloque(
    resultados_dir: Path = RESULTADOS_DIR,
    traza_path: Path = TRAZA_EJEMPLO,
    *,
    idioma: str = "es",
) -> str:
    """Genera el bloque completo (marcadores incluidos) para un README."""
    tabla = generar_tabla(resultados_dir, traza_path, idioma=idioma)
    return f"{MARCADOR_INICIO}\n{tabla}\n{MARCADOR_FIN}"


def _localizar_marcadores(texto: str) -> tuple[int, int]:
    inicio = texto.find(MARCADOR_INICIO)
    if inicio == -1:
        raise ValueError(f"falta el marcador {MARCADOR_INICIO}")
    if texto.find(MARCADOR_INICIO, inicio + 1) != -1:
        raise ValueError(f"marcador {MARCADOR_INICIO} duplicado")
    fin = texto.find(MARCADOR_FIN, inicio + len(MARCADOR_INICIO))
    if fin == -1:
        raise ValueError(f"falta el marcador {MARCADOR_FIN}")
    if texto.find(MARCADOR_FIN, fin + 1) != -1:
        raise ValueError(f"marcador {MARCADOR_FIN} duplicado")
    return inicio, fin + len(MARCADOR_FIN)


def actualizar_readmes(pares: Sequence[tuple[Path, str]]) -> None:
    """Reemplaza el bloque entre marcadores en todos los README o no escribe ninguno."""
    preparados: list[tuple[Path, str]] = []
    for ruta, bloque in pares:
        texto = ruta.read_text(encoding="utf-8")
        inicio, fin = _localizar_marcadores(texto)
        nuevo = texto[:inicio] + bloque.strip() + texto[fin:]
        preparados.append((ruta, nuevo))
    for ruta, nuevo in preparados:
        with ruta.open("w", encoding="utf-8", newline="\n") as archivo:
            archivo.write(nuevo)


def actualizar_readme(ruta: Path, bloque: str) -> None:
    """Reemplaza el bloque entre marcadores de un único README."""
    actualizar_readmes([(ruta, bloque)])


def verificar_readme(ruta: Path, bloque: str) -> str | None:
    """Devuelve un mensaje de error si el README no coincide con el bloque, o ``None``."""
    try:
        texto = ruta.read_text(encoding="utf-8")
    except OSError as exc:
        return f"{ruta}: no se pudo leer ({exc})"
    try:
        inicio, fin = _localizar_marcadores(texto)
    except ValueError as exc:
        return f"{ruta}: {exc}"
    if texto[inicio:fin].strip() != bloque.strip():
        return (
            f"{ruta}: la tabla de resultados está desincronizada con los resultados crudos; "
            "regenerarla con `python -m evals tabla-resultados`"
        )
    return None


__all__ = [
    "MARCADOR_FIN",
    "MARCADOR_INICIO",
    "README_EN",
    "README_ES",
    "TRAZA_EJEMPLO",
    "actualizar_readme",
    "actualizar_readmes",
    "generar_bloque",
    "generar_tabla",
    "verificar_readme",
]
