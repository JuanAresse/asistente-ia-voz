"""Validación offline, fixtures y composición del banco `interrupcion` v1."""

from __future__ import annotations

import copy
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path
from typing import Any

from evals.cli import main
from evals.esquema import (
    BANCOS_DIR,
    cargar_banco,
    manifiesto_de,
    sha256_banco,
    validar_archivo,
    validar_banco,
)

RUTA_BANCO = BANCOS_DIR / "interrupcion.json"
RAIZ = Path(__file__).resolve().parents[2]

CATEGORIAS_ESPERADAS = {
    "manos_libres": 3,
    "sin_voz": 2,
    "voz_corta": 1,
    "voz_en_ingles": 1,
    "interrupcion_hablando": 1,
    "interrupcion_pensando": 1,
}


def _banco() -> dict[str, Any]:
    return cargar_banco(RUTA_BANCO)


def _casos() -> list[dict[str, Any]]:
    casos: list[dict[str, Any]] = _banco()["casos"]
    return casos


def _errores(banco: dict[str, Any]) -> list[str]:
    return validar_banco(banco, nombre="interrupcion.json")


def test_banco_interrupcion_valida_y_su_manifiesto_coincide() -> None:
    ruta = RUTA_BANCO
    assert ruta.exists()
    banco = _banco()
    assert validar_archivo(ruta) == []
    assert banco["schema_version"] == 1
    assert banco["banco"] == "interrupcion"
    assert banco["version"] == 1
    assert "MIT" in banco["descripcion"]
    casos = banco["casos"]
    assert banco["n"] == len(casos) == 9
    ids = [caso["id"] for caso in casos]
    assert len(ids) == len(set(ids))
    assert banco["manifiesto"] == manifiesto_de(banco)
    assert banco["manifiesto"]["sha256"] == sha256_banco(banco)
    assert banco["manifiesto"]["n_casos"] == 9
    assert banco["manifiesto"]["categorias"] == sorted(CATEGORIAS_ESPERADAS)


def test_banco_interrupcion_cumple_composicion_por_categoria() -> None:
    conteo = Counter(caso["categoria"] for caso in _casos())
    assert dict(conteo) == CATEGORIAS_ESPERADAS
    silencios = sorted(
        caso["silencio_cierre_ms"] for caso in _casos() if caso["categoria"] == "manos_libres"
    )
    assert silencios == [500, 900, 2000]
    sin_voz = {caso["fixture"] for caso in _casos() if caso["categoria"] == "sin_voz"}
    assert sin_voz == {"silencio", "ruido"}
    corta = [caso for caso in _casos() if caso["categoria"] == "voz_corta"]
    assert len(corta) == 1 and corta[0]["esperado"]["fn_documentado"] is True
    ingles = [caso for caso in _casos() if caso["categoria"] == "voz_en_ingles"]
    assert ingles[0]["idioma"] == "en"
    fases = {
        caso["categoria"]: caso["esperado"]["fase_interrupcion"]
        for caso in _casos()
        if caso["categoria"].startswith("interrupcion_")
    }
    assert fases == {
        "interrupcion_hablando": "hablando",
        "interrupcion_pensando": "pensando",
    }
    for caso in _casos():
        if caso["categoria"].startswith("interrupcion_"):
            assert caso["esperado"]["persistido_interrumpido"] is True
            assert caso["esperado"]["contexto_siguiente"]["mensajes_previos_contienen"]


def test_fixtures_y_etiquetas_del_banco_existen_y_coinciden_en_hash() -> None:
    banco = _banco()
    fixtures = banco["fixtures"]
    assert set(fixtures) == {
        "manos-libres",
        "interrupcion",
        "silencio",
        "ruido",
        "voz-corta",
        "voz-ingles",
    }
    for nombre, datos in fixtures.items():
        wav = RAIZ / datos["wav"]
        etiquetas_ruta = RAIZ / datos["etiquetas"]
        assert wav.exists(), nombre
        assert etiquetas_ruta.exists(), nombre
        assert hashlib.sha256(wav.read_bytes()).hexdigest() == datos["wav_sha256"]
        assert hashlib.sha256(etiquetas_ruta.read_bytes()).hexdigest() == datos["etiquetas_sha256"]
        etiquetas = json.loads(etiquetas_ruta.read_text(encoding="utf-8"))
        assert etiquetas["id"] == nombre
        assert etiquetas["pii"].startswith("sin PII")
        formato = etiquetas["formato"]
        assert formato["tasa_hz"] == 22050
        assert formato["canales"] == 1
        assert formato["bits"] == 16
        duracion = formato["duracion_ms"]
        intervalos = etiquetas["intervalos"]
        assert intervalos and intervalos[0]["inicio_ms"] == 0
        assert intervalos[-1]["fin_ms"] == duracion
        for anterior, siguiente in itertools.pairwise(intervalos):
            assert anterior["fin_ms"] == siguiente["inicio_ms"]
        for intervalo in intervalos:
            assert intervalo["fin_ms"] > intervalo["inicio_ms"]
            assert intervalo["tipo"] in {"voz", "silencio", "ruido"}
        assert etiquetas["tramos_voz"] == [
            {"inicio_ms": i["inicio_ms"], "fin_ms": i["fin_ms"]}
            for i in intervalos
            if i["tipo"] == "voz"
        ]
    assert not fixtures["silencio"]["wav"].endswith("manos-libres.wav")
    # El silencio y el ruido no tienen tramos de voz; la voz corta dura < 250 ms.
    voz_corta = json.loads((RAIZ / fixtures["voz-corta"]["etiquetas"]).read_text("utf-8"))
    tramos_cortos = voz_corta["tramos_voz"]
    assert len(tramos_cortos) == 1
    assert tramos_cortos[0]["fin_ms"] - tramos_cortos[0]["inicio_ms"] < 250
    for nombre in ("silencio", "ruido"):
        etiquetas = json.loads((RAIZ / fixtures[nombre]["etiquetas"]).read_text("utf-8"))
        assert etiquetas["tramos_voz"] == []
    ingles = json.loads((RAIZ / fixtures["voz-ingles"]["etiquetas"]).read_text("utf-8"))
    assert ingles["tramos_voz"]


def test_banco_interrupcion_rechaza_cambios_invalidos() -> None:
    base = _banco()

    duplicado = copy.deepcopy(base)
    duplicado["casos"].append(copy.deepcopy(duplicado["casos"][0]))
    duplicado["n"] = len(duplicado["casos"])
    duplicado["manifiesto"] = manifiesto_de(duplicado)
    assert any("duplicado" in error for error in _errores(duplicado))

    hash_manipulado = copy.deepcopy(base)
    hash_manipulado["manifiesto"]["sha256"] = "0" * 64
    assert any("hash" in error for error in _errores(hash_manipulado))

    sin_n = copy.deepcopy(base)
    del sin_n["n"]
    sin_n["manifiesto"] = manifiesto_de(sin_n)
    assert any("'n'" in error for error in _errores(sin_n))

    fixture_inexistente = copy.deepcopy(base)
    fixture_inexistente["casos"][0]["fixture"] = "no-existe"
    fixture_inexistente["manifiesto"] = manifiesto_de(fixture_inexistente)
    assert any("no-existe" in error for error in _errores(fixture_inexistente))

    hash_wav = copy.deepcopy(base)
    hash_wav["fixtures"]["manos-libres"]["wav_sha256"] = "1" * 64
    hash_wav["manifiesto"] = manifiesto_de(hash_wav)
    assert any("wav_sha256" in error for error in _errores(hash_wav))

    categoria = copy.deepcopy(base)
    categoria["casos"][0]["categoria"] = "otra"
    categoria["manifiesto"] = manifiesto_de(categoria)
    assert any("categoria" in error.lower() for error in _errores(categoria))

    guion = copy.deepcopy(base)
    guion["casos"][0]["guion_fake"]["chat_replies"] = []
    guion["manifiesto"] = manifiesto_de(guion)
    assert any("chat_replies" in error for error in _errores(guion))

    sin_transcripciones = copy.deepcopy(base)
    del sin_transcripciones["casos"][0]["guion_fake"]["transcriptions"]
    sin_transcripciones["manifiesto"] = manifiesto_de(sin_transcripciones)
    assert any("transcriptions" in error for error in _errores(sin_transcripciones))

    esperado_vacio = copy.deepcopy(base)
    esperado_vacio["casos"][0]["esperado"] = {}
    esperado_vacio["manifiesto"] = manifiesto_de(esperado_vacio)
    assert any("esperado" in error for error in _errores(esperado_vacio))

    cierre_invalido = copy.deepcopy(base)
    cierre_invalido["casos"][0]["silencio_cierre_ms"] = 123
    cierre_invalido["manifiesto"] = manifiesto_de(cierre_invalido)
    assert any("silencio_cierre_ms" in error for error in _errores(cierre_invalido))


def test_banco_interrupcion_no_contiene_claves_ni_credenciales() -> None:
    texto = RUTA_BANCO.read_text(encoding="utf-8")
    assert "sk-" not in texto
    assert "Bearer " not in texto
    assert "authorization" not in texto.lower()


def test_cli_valida_interrupcion_y_guia_run_al_arnes_de_navegador(
    capsys: Any,
) -> None:
    assert main(["validar", "--banco", "interrupcion"]) == 0
    salida = capsys.readouterr()
    assert "OK interrupcion.json" in salida.out
    assert "banco=interrupcion" in salida.out
    assert "n=9" in salida.out

    assert main(["run", "--banco", "interrupcion", "--modo", "fake", "--no-guardar"]) == 1
    salida = capsys.readouterr()
    assert "eval:interrupcion" in (salida.out + salida.err)
