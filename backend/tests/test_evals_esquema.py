"""Pruebas del esquema de bancos v1, validador offline y manifiesto SHA-256."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from app.tools import crear_registro
from evals.cli import main
from evals.esquema import (
    BANCOS_DIR,
    HERRAMIENTAS_REGISTRO,
    cargar_banco,
    manifiesto_de,
    recalcular_manifiesto,
    resolver_ruta_banco,
    sha256_banco,
    validar_archivo,
    validar_banco,
)


def _caso_valido(**cambios: Any) -> dict[str, Any]:
    caso: dict[str, Any] = {
        "id": "caso-1",
        "categoria": "una_herramienta",
        "enunciado": "¿Qué hora es?",
        "esperado": {
            "herramientas": [{"nombre": "hora_fecha", "argumentos": {}, "resultado": {"ok": True}}],
            "sin_herramientas": False,
            "estado_turno": "completado",
            "pasos_max": 2,
            "texto_no_vacio": True,
        },
        "guion_fake": {
            "chat_replies": [
                {
                    "texto": "",
                    "tool_calls": [{"id": "call_1", "name": "hora_fecha", "arguments": {}}],
                },
                {"texto": "Son las diez."},
            ]
        },
    }
    caso.update(cambios)
    return caso


def _banco_valido(**cambios: Any) -> dict[str, Any]:
    banco: dict[str, Any] = {
        "schema_version": 1,
        "banco": "tool_calling",
        "version": 1,
        "descripcion": "Banco de prueba",
        "casos": [_caso_valido()],
    }
    banco.update(cambios)
    return banco


def _escribir(ruta: Path, datos: dict[str, Any]) -> Path:
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return ruta


def _errores(banco: dict[str, Any]) -> list[str]:
    return validar_banco(banco, nombre="prueba.json")


def test_banco_tool_calling_real_valida_y_su_manifiesto_coincide() -> None:
    ruta = BANCOS_DIR / "tool_calling.json"
    assert ruta.exists()
    datos = cargar_banco(ruta)

    assert validar_archivo(ruta) == []
    manifiesto = datos["manifiesto"]
    assert manifiesto == manifiesto_de(datos)
    assert manifiesto["sha256"] == sha256_banco(datos)
    assert manifiesto["n_casos"] == 50
    assert len(datos["casos"]) == 50
    assert manifiesto["categorias"] == sorted({caso["categoria"] for caso in datos["casos"]})
    ids = [caso["id"] for caso in datos["casos"]]
    assert len(ids) == len(set(ids))
    nombres_esperados = {
        herramienta["nombre"]
        for caso in datos["casos"]
        for herramienta in caso["esperado"]["herramientas"]
    }
    assert nombres_esperados <= set(HERRAMIENTAS_REGISTRO)


def test_recalcular_manifiesto_es_estable_y_detecta_cambios(tmp_path: Path) -> None:
    ruta = _escribir(tmp_path / "tool_calling.json", _banco_valido())
    errores = validar_archivo(ruta)
    assert errores and any("manifiesto" in error for error in errores)

    primero = recalcular_manifiesto(ruta)
    assert len(primero["sha256"]) == 64
    assert validar_archivo(ruta) == []
    segundo = recalcular_manifiesto(ruta)
    assert segundo["sha256"] == primero["sha256"]

    datos = cargar_banco(ruta)
    datos["casos"][0]["enunciado"] = "¿Qué hora es ahora?"
    _escribir(ruta, datos)
    errores = validar_archivo(ruta)
    assert errores and any("hash" in error for error in errores)

    tercero = recalcular_manifiesto(ruta)
    assert tercero["sha256"] != primero["sha256"]
    assert validar_archivo(ruta) == []


def test_sha256_es_canonico_ante_el_orden_de_claves() -> None:
    banco_a = _banco_valido()
    banco_b = copy.deepcopy(banco_a)
    caso = banco_b["casos"][0]
    caso_reordenado = {clave: caso[clave] for clave in reversed(list(caso))}
    banco_b["casos"] = [caso_reordenado]
    assert sha256_banco(banco_a) == sha256_banco(banco_b)


def test_validador_rechaza_id_duplicado() -> None:
    banco = _banco_valido(casos=[_caso_valido(), _caso_valido()])
    errores = _errores(banco)
    assert any("duplicado" in error and "caso-1" in error for error in errores)


def test_validador_rechaza_herramienta_inexistente() -> None:
    caso = _caso_valido()
    caso["esperado"]["herramientas"] = [{"nombre": "tool_fantasma", "argumentos": {}}]
    caso["guion_fake"]["chat_replies"][0]["tool_calls"] = [
        {"id": "call_1", "name": "tool_fantasma", "arguments": {}}
    ]
    errores = _errores(_banco_valido(casos=[caso]))
    assert any("tool_fantasma" in error and "registro" in error for error in errores)


def test_validador_rechaza_guion_faltante_en_modo_fake() -> None:
    caso_sin_guion = _caso_valido()
    del caso_sin_guion["guion_fake"]
    errores = _errores(_banco_valido(casos=[caso_sin_guion]))
    assert any("guion_fake" in error for error in errores)

    caso_guion_vacio = _caso_valido(guion_fake={})
    errores = _errores(_banco_valido(casos=[caso_guion_vacio]))
    assert any("guion_fake" in error for error in errores)


def test_validador_rechaza_expectativa_vacia() -> None:
    caso = _caso_valido(esperado={})
    errores = _errores(_banco_valido(casos=[caso]))
    assert any("esperado" in error for error in errores)


def test_validador_rechaza_guion_inconsistente_con_lo_esperado() -> None:
    caso = _caso_valido()
    caso["guion_fake"]["chat_replies"][0]["tool_calls"] = [
        {"id": "call_1", "name": "recuerdo", "arguments": {"accion": "guardar"}}
    ]
    errores = _errores(_banco_valido(casos=[caso]))
    assert any("no coinciden" in error for error in errores)


def test_validador_no_falla_si_una_herramienta_esperada_no_tiene_nombre() -> None:
    caso = _caso_valido()
    caso["esperado"]["herramientas"] = [{}]
    caso["guion_fake"]["chat_replies"][0]["tool_calls"] = []
    errores = _errores(_banco_valido(casos=[caso]))
    assert any("falta 'nombre'" in error for error in errores)


def test_validador_rechaza_pistas_de_argumentos_incoherentes_con_el_guion() -> None:
    caso = _caso_valido()
    caso["esperado"]["herramientas"][0]["argumentos"] = {"inventado": True}
    errores = _errores(_banco_valido(casos=[caso]))
    assert any("argumentos" in error and "inventado" in error for error in errores)


def test_validador_rechaza_sin_herramientas_incoherente() -> None:
    caso = _caso_valido()
    caso["esperado"]["sin_herramientas"] = True
    errores = _errores(_banco_valido(casos=[caso]))
    assert any("sin_herramientas" in error for error in errores)


def test_validador_rechaza_categorias_en_manifiesto_incorrectas() -> None:
    banco = _banco_valido()
    banco["manifiesto"] = manifiesto_de(banco)
    banco["manifiesto"]["categorias"] = ["otra"]
    errores = _errores(banco)
    assert any("categorias" in error for error in errores)


def test_validador_acepta_efectos_de_herramientas_ofrecidas_log_y_contiene() -> None:
    banco = _banco_valido()
    banco["casos"][0]["esperado"]["efectos"] = [
        {"tipo": "evento", "evento": "web.sources", "contiene": "https://example.com"},
        {
            "tipo": "api",
            "metodo": "GET",
            "ruta": "/api/notes",
            "contiene": "x",
            "no_contiene": "y",
        },
        {"tipo": "herramientas_ofrecidas_no_incluye", "herramientas": ["buscar_web"]},
        {"tipo": "herramientas_ofrecidas_incluye", "herramientas": ["hora_fecha"]},
        {"tipo": "log", "evento": "tool_limit_reached", "iguales": {"max_iterations": 5}},
    ]
    banco["manifiesto"] = manifiesto_de(banco)
    assert _errores(banco) == []


def test_validador_rechaza_efectos_nuevos_invalidos() -> None:
    banco = _banco_valido()
    banco["casos"][0]["esperado"]["efectos"] = [
        {"tipo": "herramientas_ofrecidas_no_incluye", "herramientas": []},
        {"tipo": "herramientas_ofrecidas_incluye", "herramientas": ["no_existe"]},
        {"tipo": "log", "evento": ""},
        {"tipo": "evento", "evento": "web.sources", "contiene": "   "},
        {
            "tipo": "api",
            "metodo": "GET",
            "ruta": "/api/notes",
            "no_contiene": "",
        },
    ]
    banco["manifiesto"] = manifiesto_de(banco)
    errores = _errores(banco)
    assert any("necesita 'herramientas'" in error for error in errores)
    assert any("no_existe" in error for error in errores)
    assert any("efecto log sin 'evento'" in error for error in errores)
    assert any("contiene" in error for error in errores)
    assert any("no_contiene" in error for error in errores)


def test_validador_rechaza_hash_manipulado() -> None:
    banco = _banco_valido()
    banco["manifiesto"] = manifiesto_de(banco)
    banco["manifiesto"]["sha256"] = "0" * 64
    errores = _errores(banco)
    assert any("hash" in error for error in errores)


def test_validador_rechaza_manifest_ausente_o_invalido() -> None:
    banco = _banco_valido()
    banco["manifiesto"] = {"algoritmo": "md5"}
    errores = _errores(banco)
    assert any("manifiesto" in error for error in errores)


def test_resolver_ruta_banco_acepta_nombre_o_ruta() -> None:
    assert resolver_ruta_banco("tool_calling") == BANCOS_DIR / "tool_calling.json"
    assert resolver_ruta_banco("bancos/tool_calling.json") == Path("bancos/tool_calling.json")


def test_cli_validar_y_manifest(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ruta = _escribir(tmp_path / "tool_calling.json", _banco_valido())

    assert main(["validar", "--banco", str(ruta)]) == 1
    salida = capsys.readouterr()
    assert "ERROR" in salida.out + salida.err

    assert main(["manifest", "--banco", str(ruta)]) == 0
    salida = capsys.readouterr()
    assert "sha256=" in salida.out

    assert main(["validar", "--banco", str(ruta)]) == 0
    salida = capsys.readouterr()
    assert "OK" in salida.out
    assert cargar_banco(ruta)["manifiesto"]["sha256"] == sha256_banco(cargar_banco(ruta))

    assert main(["validar"]) == 0
    salida = capsys.readouterr()
    assert "OK" in salida.out and "tool_calling" in salida.out


def test_cli_validar_falla_con_banco_inexistente(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["validar", "--banco", str(tmp_path / "no-existe.json")]) == 1
    salida = capsys.readouterr()
    assert "ERROR" in salida.out + salida.err


def test_lista_de_herramientas_del_validador_coincide_con_el_registro_real() -> None:
    registro = crear_registro(
        open_meteo_geocoding_url="http://127.0.0.1:1/geocode",
        open_meteo_forecast_url="http://127.0.0.1:1/forecast",
        busqueda_web_nativa=True,
    )
    assert list(HERRAMIENTAS_REGISTRO) == registro.nombres
    sin_busqueda = crear_registro(
        open_meteo_geocoding_url="http://127.0.0.1:1/geocode",
        open_meteo_forecast_url="http://127.0.0.1:1/forecast",
        busqueda_web_nativa=False,
    )
    assert list(HERRAMIENTAS_REGISTRO) == [*sin_busqueda.nombres, "buscar_web"]
