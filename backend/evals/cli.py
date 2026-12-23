"""CLI del arnés de evals: ``python -m evals`` desde ``backend/``."""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
import warnings
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from evals.esquema import (
    BANCOS_DIR,
    cargar_banco,
    recalcular_manifiesto,
    resolver_ruta_banco,
    resumen_banco,
    validar_archivo,
)
from evals.go_real import ClaveGoAusente, PresupuestoExcedidoError
from evals.resultados import RESULTADOS_DIR, guardar_resultado
from evals.tablas import tablas_markdown

SALIDA_REPORTE_DEFECTO = Path(__file__).resolve().parents[2] / "docs" / "evaluacion-voz.md"


def _entero_positivo(texto: str) -> int:
    try:
        valor = int(texto)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("debe ser un entero") from exc
    if valor < 1:
        raise argparse.ArgumentTypeError("debe ser >= 1")
    return valor


def _flotante_positivo(texto: str) -> float:
    try:
        valor = float(texto)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("debe ser un numero") from exc
    if valor <= 0:
        raise argparse.ArgumentTypeError("debe ser > 0")
    return valor


def _rutas_de_bancos(valores: Sequence[str] | None) -> list[Path]:
    if valores:
        return [resolver_ruta_banco(valor) for valor in valores]
    return sorted(BANCOS_DIR.glob("*.json"))


def _comando_validar(args: argparse.Namespace) -> int:
    rutas = _rutas_de_bancos(args.banco)
    if not rutas:
        print(f"ERROR: no hay bancos en {BANCOS_DIR}", file=sys.stderr)
        return 1
    hay_errores = False
    for ruta in rutas:
        errores = validar_archivo(ruta)
        if errores:
            hay_errores = True
            for error in errores:
                print(f"ERROR {error}", file=sys.stderr)
            continue
        banco = cargar_banco(ruta)
        resumen = resumen_banco(banco)
        print(
            f"OK {ruta.name}: banco={resumen['id']} version={resumen['version']} "
            f"n={resumen['n']} sha256={resumen['sha256']}"
        )
    return 1 if hay_errores else 0


def _comando_manifest(args: argparse.Namespace) -> int:
    rutas = _rutas_de_bancos(args.banco)
    if not rutas:
        print(f"ERROR: no hay bancos en {BANCOS_DIR}", file=sys.stderr)
        return 1
    hay_errores = False
    for ruta in rutas:
        if not ruta.exists():
            print(f"ERROR {ruta}: no existe", file=sys.stderr)
            hay_errores = True
            continue
        try:
            manifiesto = recalcular_manifiesto(ruta)
        except ValueError as exc:
            print(f"ERROR {exc}", file=sys.stderr)
            hay_errores = True
            continue
        print(
            f"Manifiesto actualizado: {ruta} sha256={manifiesto['sha256']} "
            f"n_casos={manifiesto['n_casos']} categorias={manifiesto['categorias']}"
        )
    return 1 if hay_errores else 0


def _imprimir_resumen_latencia(resultado: Mapping[str, Any]) -> None:
    resumen: Mapping[str, Any] = resultado.get("resumen") or {}
    datos_banco: Mapping[str, Any] = resultado.get("banco") or {}
    modo = str(resultado.get("modo", ""))
    print(
        f"Banco: {datos_banco.get('id')} v{datos_banco.get('version')} "
        f"sha256={datos_banco.get('sha256')} n={resumen.get('n')}"
    )
    if modo == "fake":
        print(
            "Modo: fake (determinista; overhead propio sin red ni modelo; "
            "verifica el arnés y el contrato)"
        )
    elif modo == "opencode-go":
        print(
            "Modo: opencode-go (real: chat y embeddings reales contra OpenCode Go; "
            "audio falso determinista; incluye red y modelo)"
        )
    else:
        print(f"Modo: {modo}")
    estados = resumen.get("estados") or {}
    print(
        "Estados: "
        + " ".join(
            f"{estado}={cantidad}"
            for estado, cantidad in estados.items()
            if isinstance(cantidad, int) and cantidad > 0
        )
        + f" (aciertos de expectativas {resumen.get('aciertos')}/{resumen.get('n')})"
    )
    primer_audio = resumen.get("primer_audio_ms") or {}
    print(
        f"Primer audio ms p50={primer_audio.get('p50')} p95={primer_audio.get('p95')} "
        f"n={primer_audio.get('n')}"
    )
    etapas = resumen.get("etapas_ms") or {}
    for etapa in ("stt_ms", "contexto_ms", "primer_delta_ms", "tts_ms", "total_ms"):
        stats = etapas.get(etapa) or {}
        print(f"  {etapa}: p50={stats.get('p50')} p95={stats.get('p95')} n={stats.get('n')}")
    tokens = resumen.get("tokens") or {}
    print(
        f"Tokens: entrada={tokens.get('entrada')} salida={tokens.get('salida')} "
        f"total={tokens.get('total')} disponible={tokens.get('disponible')}"
    )
    costo = resumen.get("costo_usd")
    print("Costo: no disponible" if costo is None else f"Costo USD: {costo}")
    uso_proveedor = resultado.get("uso_proveedor")
    if isinstance(uso_proveedor, Mapping):
        totales = uso_proveedor.get("totales")
        if isinstance(totales, Mapping):
            print(
                f"Uso proveedor: llamadas={totales.get('llamadas')} "
                f"upstream={totales.get('llamadas_upstream')} "
                f"list_cost_usd={totales.get('list_cost_usd')} "
                f"costo_usd={totales.get('costo_usd')} "
                f"billing_source={totales.get('billing_source')}"
            )
    tasa_error = float(resumen.get("tasa_error") or 0.0) * 100
    ic = resumen.get("tasa_error_ic95_wilson") or [0.0, 1.0]
    print(
        f"Tasa de error: {tasa_error:.1f}% ({resumen.get('fallidos')}/{resumen.get('intentos')} "
        f"Turnos fallidos; IC95% Wilson=[{float(ic[0]) * 100:.1f}%, {float(ic[1]) * 100:.1f}%])"
    )
    for caso in resultado.get("casos") or []:
        if not isinstance(caso, Mapping) or caso.get("passed") is True:
            continue
        print(f"FALLO {caso.get('id')}: estado={caso.get('estado')}")
        error = caso.get("error")
        if isinstance(error, Mapping):
            print(f"  error: {dict(error)}")
        for mensaje in caso.get("errores") or []:
            print(f"  - {mensaje}")


def _imprimir_resumen(resultado: Mapping[str, Any], banco: Mapping[str, Any]) -> None:
    if banco.get("banco") == "latencia" or "etapas_ms" in (resultado.get("resumen") or {}):
        _imprimir_resumen_latencia(resultado)
        return
    resumen: Mapping[str, Any] = resultado.get("resumen") or {}
    datos_banco: Mapping[str, Any] = resultado.get("banco") or {}
    modo = str(resultado.get("modo", ""))
    ic = resumen.get("ic95_wilson") or [0.0, 1.0]
    latencia = resumen.get("latencia_ms") or {}
    tokens = resumen.get("tokens") or {}
    print(
        f"Banco: {datos_banco.get('id')} v{datos_banco.get('version')} "
        f"sha256={datos_banco.get('sha256')} n={resumen.get('n')}"
    )
    if modo == "fake":
        print(
            "Modo: fake (determinista; verifica el arnés y el contrato, no la calidad de un modelo)"
        )
    elif modo == "opencode-go":
        print(
            "Modo: opencode-go (real: chat y embeddings reales; audio falso determinista; "
            "verifica seleccion de Herramientas/Memoria con el modelo real)"
        )
    else:
        print(f"Modo: {modo}")
    exactitud = float(resumen.get("exactitud") or 0.0) * 100
    print(
        f"Aciertos: {resumen.get('aciertos')}/{resumen.get('n')} "
        f"exactitud={exactitud:.1f}% "
        f"IC95% Wilson=[{float(ic[0]) * 100:.1f}%, {float(ic[1]) * 100:.1f}%]"
    )
    if "latencia_inyeccion_ms" in resumen:
        inyeccion = resumen.get("latencia_inyeccion_ms") or {}
        print(
            f"Latencia de inyección ms p50={inyeccion.get('p50')} p95={inyeccion.get('p95')} "
            "(fin de STT -> prompt listo)"
        )
        print(
            f"Contaminación entre Perfiles: {resultado.get('contaminacion_perfiles')} (esperado 0)"
        )
        print(f"Duplicados residuales: {resultado.get('duplicados_residuales')} (esperado 0)")
        tokens_mem = resumen.get("tokens")
        if isinstance(tokens_mem, Mapping):
            print(
                f"Tokens: entrada={tokens_mem.get('entrada')} salida={tokens_mem.get('salida')} "
                f"total={tokens_mem.get('total')} disponible={tokens_mem.get('disponible')}"
            )
        costo_mem = resumen.get("costo_usd")
        if "costo_usd" in resumen:
            print("Costo: no disponible" if costo_mem is None else f"Costo USD: {costo_mem}")
    else:
        print(
            f"Latencia total ms p50={latencia.get('p50')} p95={latencia.get('p95')} "
            f"pasos_medios={resumen.get('pasos_medios')}"
        )
        print(
            f"Tokens: entrada={tokens.get('entrada')} salida={tokens.get('salida')} "
            f"total={tokens.get('total')} disponible={tokens.get('disponible')}"
        )
        costo = resumen.get("costo_usd")
        print("Costo: no disponible" if costo is None else f"Costo USD: {costo}")
    literal = resumen.get("aciertos_literal")
    if literal is not None:
        print(
            f"Grader literal: {literal}/{resumen.get('n')} "
            f"(criterio equivalencia: {resumen.get('aciertos')}/{resumen.get('n')})"
        )
    tasa_error = float(resumen.get("tasa_error") or 0.0) * 100
    print(f"Tasa de error: {tasa_error:.1f}% ({resumen.get('errores')} errores de ejecución)")

    enunciados: dict[str, str] = {}
    casos_banco = banco.get("casos")
    if isinstance(casos_banco, list):
        for caso in casos_banco:
            if isinstance(caso, Mapping):
                enunciados[str(caso.get("id", ""))] = str(caso.get("enunciado", ""))
    casos_resultado = resultado.get("casos")
    if isinstance(casos_resultado, list):
        for caso in casos_resultado:
            if not isinstance(caso, Mapping) or caso.get("passed") is True:
                continue
            etiqueta = "ERROR" if caso.get("estado") == "error" else "FALLO"
            id_caso = str(caso.get("id", ""))
            print(f"{etiqueta} {id_caso}: enunciado={enunciados.get(id_caso, '')!r}")
            error = caso.get("error")
            if isinstance(error, Mapping):
                print(f"  error: {dict(error)}")
            errores = caso.get("errores")
            if isinstance(errores, list):
                for mensaje in errores:
                    print(f"  - {mensaje}")


def _comando_run(args: argparse.Namespace) -> int:
    if args.modo == "opencode-console":
        print(
            "ERROR: modo opencode-console (audio real con OpenCode Console) pendiente de "
            "créditos; no implementado en Fase B (ticket 14)",
            file=sys.stderr,
        )
        return 1
    ruta = resolver_ruta_banco(args.banco)
    errores = validar_archivo(ruta)
    if errores:
        for error in errores:
            print(f"ERROR {error}", file=sys.stderr)
        return 1
    try:
        banco = cargar_banco(ruta)
        if banco.get("banco") == "interrupcion":
            print(
                "ERROR el banco 'interrupcion' se ejecuta en el navegador (Playwright), no en "
                "el arnés de backend: levantá app compilada + backend + Proveedor falso y corré "
                "`npm run eval:interrupcion` en frontend/.",
                file=sys.stderr,
            )
            return 1
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message="Using `httpx` with `starlette.testclient` is deprecated",
            )
            from evals.arnes import ejecutar_banco

        presupuesto = args.presupuesto_max_usd
        if presupuesto is None and args.modo == "opencode-go":
            presupuesto = 2.0
        checkpoint: Path | None = None
        if not args.no_guardar and args.salida:
            candidato = Path(args.salida)
            if not candidato.is_dir():
                checkpoint = candidato
        resultado = ejecutar_banco(
            banco,
            modo=args.modo,
            semilla=args.semilla,
            repeticiones=args.repeticiones,
            max_casos=args.max_casos,
            presupuesto_max_usd=presupuesto,
            modelo_chat=args.modelo_chat,
            modelo_embeddings=args.modelo_embeddings,
            checkpoint=checkpoint,
        )
    except ClaveGoAusente as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except PresupuestoExcedidoError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(
            f"ERROR no se pudo ejecutar el banco {args.banco}: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 1
    if not args.no_guardar:
        ruta_salida = guardar_resultado(resultado, ruta=Path(args.salida) if args.salida else None)
        print(f"Resultado guardado en: {ruta_salida}")
    _imprimir_resumen(resultado, banco)
    resumen: Mapping[str, Any] = resultado["resumen"]
    paso_todo = resumen["n"] > 0 and resumen["aciertos"] == resumen["n"] and resumen["errores"] == 0
    return 0 if paso_todo else 1


def _comando_tablas(args: argparse.Namespace) -> int:
    rutas = (
        [Path(valor) for valor in args.resultados]
        if args.resultados
        else sorted(RESULTADOS_DIR.glob("*.json"))
    )
    if not rutas:
        print(f"ERROR: no hay resultados en {RESULTADOS_DIR}", file=sys.stderr)
        return 1
    bloques: list[str] = []
    for ruta in rutas:
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"ERROR {ruta}: no se pudo leer el resultado ({exc})", file=sys.stderr)
            return 1
        if not isinstance(datos, dict):
            print(f"ERROR {ruta}: el resultado debe ser un objeto JSON", file=sys.stderr)
            return 1
        bloques.append(tablas_markdown(datos))
    print("\n\n".join(bloques))
    return 0


def _comando_reporte(args: argparse.Namespace) -> int:
    from evals.reporte import generar_reporte

    resultados_dir = Path(args.resultados) if args.resultados else RESULTADOS_DIR
    bancos_dir = Path(args.bancos) if args.bancos else BANCOS_DIR
    salida = Path(args.salida) if args.salida else SALIDA_REPORTE_DEFECTO
    if not resultados_dir.is_dir():
        print(f"ERROR: no existe el directorio de resultados {resultados_dir}", file=sys.stderr)
        return 1
    try:
        contenido = generar_reporte(resultados_dir, bancos_dir)
    except Exception as exc:
        print(
            f"ERROR no se pudo generar el reporte: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 1
    if args.verificar:
        if not salida.exists():
            print(
                f"ERROR: {salida} no existe; generarlo con `python -m evals reporte`",
                file=sys.stderr,
            )
            return 1
        actual = salida.read_text(encoding="utf-8")
        if actual != contenido:
            print(
                f"ERROR: {salida} está desincronizado con los resultados crudos; "
                "regenerarlo con `python -m evals reporte`",
                file=sys.stderr,
            )
            return 1
        print(f"OK {salida} coincide con los resultados crudos")
        return 0
    salida.parent.mkdir(parents=True, exist_ok=True)
    with salida.open("w", encoding="utf-8", newline="\n") as archivo:
        archivo.write(contenido)
    print(f"Reporte guardado en: {salida}")
    return 0


def _comando_tabla_resultados(args: argparse.Namespace) -> int:
    from evals.tabla_resultados import (
        README_EN,
        README_ES,
        TRAZA_EJEMPLO,
        actualizar_readmes,
        generar_bloque,
        verificar_readme,
    )

    resultados_dir = Path(args.resultados) if args.resultados else RESULTADOS_DIR
    readme_es = Path(args.readme) if args.readme else README_ES
    readme_en = Path(args.readme_en) if args.readme_en else README_EN
    traza = Path(args.traza) if args.traza else TRAZA_EJEMPLO
    if not resultados_dir.is_dir():
        print(f"ERROR: no existe el directorio de resultados {resultados_dir}", file=sys.stderr)
        return 1
    bloques = [
        (readme_es, generar_bloque(resultados_dir, traza, idioma="es")),
        (readme_en, generar_bloque(resultados_dir, traza, idioma="en")),
    ]
    if args.verificar:
        errores = [
            error
            for ruta, bloque in bloques
            if (error := verificar_readme(ruta, bloque)) is not None
        ]
        for error in errores:
            print(f"ERROR: {error}", file=sys.stderr)
        if errores:
            return 1
        print(f"OK {readme_es} y {readme_en} coinciden con los resultados crudos")
        return 0
    try:
        actualizar_readmes(bloques)
    except (OSError, ValueError) as exc:
        print(f"ERROR: no se pudo actualizar el README: {exc}", file=sys.stderr)
        return 1
    print(f"Tabla de resultados guardada en: {readme_es} y {readme_en}")
    return 0


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m evals",
        description="Arnés de evals de voz de Vox: bancos, validador, corridas y tablas.",
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    validar = sub.add_parser(
        "validar", help="Valida bancos offline (esquema, expectativas y manifiesto)"
    )
    validar.add_argument(
        "--banco",
        action="append",
        default=None,
        help="Nombre o ruta de un banco; repetible (por defecto, todos los de evals/bancos)",
    )
    validar.set_defaults(func=_comando_validar)

    manifest = sub.add_parser("manifest", help="Recalcula el manifiesto SHA-256 de los bancos")
    manifest.add_argument(
        "--banco",
        action="append",
        default=None,
        help="Nombre o ruta de un banco; repetible (por defecto, todos los de evals/bancos)",
    )
    manifest.set_defaults(func=_comando_manifest)

    run = sub.add_parser(
        "run", help="Ejecuta un banco contra el backend real y escribe el resultado crudo"
    )
    run.add_argument(
        "--banco",
        default="tool_calling",
        help="Nombre o ruta del banco JSON (por defecto: tool_calling)",
    )
    run.add_argument(
        "--modo",
        choices=["fake", "opencode-go", "opencode-console"],
        default="fake",
        help=(
            "Modo de corrida: fake (Proveedor falso, sin red), opencode-go "
            "(chat y embeddings reales de OpenCode Go, audio falso determinista) u "
            "opencode-console (previsto: audio real con OpenCode Console, pendiente de "
            "créditos; no implementado, devuelve código 1)"
        ),
    )
    run.add_argument(
        "--salida",
        default=None,
        help=(
            "Ruta del JSON de resultado o directorio existente; por defecto "
            "evals/resultados/<YYYYMMDD-HHMMSS>-<banco>-<modo>.json"
        ),
    )
    run.add_argument(
        "--no-guardar",
        action="store_true",
        help="Ejecuta sin escribir el resultado crudo (útil en CI o dry-run)",
    )
    run.add_argument(
        "--semilla", type=int, default=0, help="Semilla fija registrada en la configuración"
    )
    run.add_argument(
        "--repeticiones",
        type=_entero_positivo,
        default=1,
        help="Repeticiones por caso (por defecto 1)",
    )
    run.add_argument(
        "--max-casos",
        type=_entero_positivo,
        default=None,
        help="Limita a los primeros N casos del banco (dry-run)",
    )
    run.add_argument(
        "--presupuesto-max-usd",
        type=_flotante_positivo,
        default=None,
        help="Tope de gasto real en USD para modo opencode-go (por defecto 2.0)",
    )
    run.add_argument(
        "--modelo-chat",
        default=None,
        help="Modelo de chat real en modo opencode-go (por defecto deepseek-v4.1-flash)",
    )
    run.add_argument(
        "--modelo-embeddings",
        default=None,
        help="Modelo de embeddings real en modo opencode-go (por defecto text-embedding-3-small)",
    )
    run.set_defaults(func=_comando_run)

    tablas = sub.add_parser("tablas", help="Genera tablas Markdown desde resultados crudos JSON")
    tablas.add_argument(
        "resultados",
        nargs="*",
        help="Rutas de resultados JSON; por defecto todos los de evals/resultados",
    )
    tablas.set_defaults(func=_comando_tablas)

    reporte = sub.add_parser(
        "reporte",
        help="Genera o verifica docs/evaluacion-voz.md desde los resultados crudos JSON",
    )
    reporte.add_argument(
        "--resultados",
        default=None,
        help=f"Directorio de resultados crudos (por defecto {RESULTADOS_DIR})",
    )
    reporte.add_argument(
        "--bancos",
        default=None,
        help=f"Directorio de bancos para enlazar metadatos (por defecto {BANCOS_DIR})",
    )
    reporte.add_argument(
        "--salida",
        default=None,
        help=f"Ruta del reporte Markdown (por defecto {SALIDA_REPORTE_DEFECTO})",
    )
    reporte.add_argument(
        "--verificar",
        action="store_true",
        help="No escribe: falla si el reporte existente difiere del generado",
    )
    reporte.set_defaults(func=_comando_reporte)

    tabla_resultados = sub.add_parser(
        "tabla-resultados",
        help="Genera o verifica la tabla de resultados de README.md y README.en.md desde JSON",
    )
    tabla_resultados.add_argument(
        "--resultados",
        default=None,
        help=f"Directorio de resultados crudos (por defecto {RESULTADOS_DIR})",
    )
    tabla_resultados.add_argument(
        "--traza",
        default=None,
        help="Ruta del JSON OTLP de la traza de ejemplo (por defecto docs/observabilidad)",
    )
    tabla_resultados.add_argument(
        "--readme",
        default=None,
        help="README en español (por defecto README.md en la raíz del repo)",
    )
    tabla_resultados.add_argument(
        "--readme-en",
        dest="readme_en",
        default=None,
        help="README en inglés (por defecto README.en.md en la raíz del repo)",
    )
    tabla_resultados.add_argument(
        "--verificar",
        action="store_true",
        help="No escribe: falla si alguno de los README difiere de la tabla generada",
    )
    tabla_resultados.set_defaults(func=_comando_tabla_resultados)
    return parser


def _configurar_salida_sin_errores() -> None:
    """Evita UnicodeEncodeError al imprimir en consolas con codificación limitada."""
    for nombre in ("stdout", "stderr"):
        flujo = getattr(sys, nombre, None)
        reconfigurar = getattr(flujo, "reconfigure", None)
        if callable(reconfigurar):
            with contextlib.suppress(OSError, ValueError):
                reconfigurar(errors="replace")


def main(argv: Sequence[str] | None = None) -> int:
    _configurar_salida_sin_errores()
    parser = construir_parser()
    args = parser.parse_args(argv)
    funcion = args.func
    resultado: int = funcion(args)
    return resultado
