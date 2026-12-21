"""CLI del arnés de evals: ``python -m evals`` desde ``backend/``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from evals.esquema import (
    BANCOS_DIR,
    cargar_banco,
    recalcular_manifiesto,
    resolver_ruta_banco,
    resumen_banco,
    validar_archivo,
)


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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = construir_parser()
    args = parser.parse_args(argv)
    funcion = args.func
    resultado: int = funcion(args)
    return resultado
