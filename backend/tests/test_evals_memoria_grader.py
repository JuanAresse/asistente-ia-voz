"""Pruebas del grader determinista de Memoria (expectativas, fugas y duplicados)."""

from __future__ import annotations

import copy
from typing import Any

from evals.esquema import BANCOS_DIR, cargar_banco
from evals.grader import HerramientaObservada
from evals.memoria import (
    ObservacionEscenario,
    PasoObservadoMemoria,
    ResultadoGraderMemoria,
    evaluar_escenario_memoria,
)

MEMORIA = BANCOS_DIR / "memoria.json"


def _caso(id_caso: str) -> dict[str, Any]:
    datos = cargar_banco(MEMORIA)
    for caso in datos["casos"]:
        if caso["id"] == id_caso:
            return copy.deepcopy(caso)
    raise AssertionError(f"no existe el caso {id_caso}")


def _paso(
    indice: int,
    perfil: str,
    *,
    estado: str = "completado",
    herramientas: list[HerramientaObservada] | None = None,
    recuerdos_inyectados: int = 0,
    modo_recuperacion: str = "fallback",
    prompt_recuerdos: list[str] | None = None,
    prompt_encontrado: bool = True,
    contexto_ms: float = 2.5,
) -> PasoObservadoMemoria:
    return PasoObservadoMemoria(
        indice=indice,
        perfil=perfil,
        estado_turno=estado,
        eventos=[{"type": "assistant.done", "status": estado}],
        turn_metrics={
            "estado": estado,
            "contexto_ms": contexto_ms,
            "recuerdos_inyectados": recuerdos_inyectados,
            "modo_recuperacion": modo_recuperacion,
        },
        herramientas=list(herramientas or []),
        prompt_recuerdos=list(prompt_recuerdos or []),
        prompt_encontrado=prompt_encontrado,
    )


def _observacion_nombre() -> ObservacionEscenario:
    herramienta = HerramientaObservada(
        nombre="recuerdo",
        call_id="call_recuerdo_nombre",
        ok=True,
        argumentos={"accion": "guardar", "contenido": "El Usuario se llama Ana"},
        resultado={"ok": True},
    )
    return ObservacionEscenario(
        pasos=[
            _paso(0, "A", herramientas=[herramienta]),
            _paso(
                1,
                "A",
                recuerdos_inyectados=1,
                modo_recuperacion="vectorial",
                prompt_recuerdos=["El Usuario se llama Ana"],
            ),
        ],
        recuerdos_finales={
            "A": [
                {
                    "id": "id-ana",
                    "contenido": "El Usuario se llama Ana",
                    "critico": True,
                }
            ]
        },
    )


def test_grader_memoria_acepta_observacion_correcta() -> None:
    resultado = evaluar_escenario_memoria(
        _caso("mem-001-guardar-explicito-nombre"), _observacion_nombre()
    )
    assert isinstance(resultado, ResultadoGraderMemoria)
    assert resultado.errores == ()
    assert resultado.contaminacion_perfiles == 0
    assert resultado.duplicados_residuales == 0


def test_grader_memoria_falla_con_expectativa_incorrecta_en_recuerdos_y_prompt() -> None:
    caso = _caso("mem-001-guardar-explicito-nombre")
    caso["esperado"]["recuerdos"]["A"]["exactos"] = ["El Usuario se llama Bea"]
    caso["esperado"]["recuerdos"]["A"]["cantidad"] = 2
    caso["esperado"]["prompt"][0]["contiene"] = ["El Usuario se llama Bea"]
    caso["esperado"]["metricas"][1]["recuerdos_inyectados"] = 5

    resultado = evaluar_escenario_memoria(caso, _observacion_nombre())
    texto = "\n".join(resultado.errores)
    assert resultado.errores
    assert "exactos" in texto
    assert "cantidad" in texto
    assert "no contiene 'El Usuario se llama Bea'" in texto
    assert "recuerdos_inyectados" in texto
    assert resultado.contaminacion_perfiles == 0
    assert resultado.duplicados_residuales == 0


def test_grader_memoria_falla_si_la_herramienta_o_el_estado_no_coinciden() -> None:
    caso = _caso("mem-001-guardar-explicito-nombre")
    observacion = _observacion_nombre()
    herramienta = observacion.pasos[0].herramientas[0]
    mala = HerramientaObservada(
        nombre="recuerdo",
        call_id=herramienta.call_id,
        ok=False,
        error="memoria_no_disponible",
        argumentos={"accion": "guardar", "contenido": "Otra cosa"},
        resultado={"ok": False},
    )
    observacion = ObservacionEscenario(
        pasos=[
            _paso(0, "A", herramientas=[mala]),
            observacion.pasos[1],
        ],
        recuerdos_finales=observacion.recuerdos_finales,
    )
    resultado = evaluar_escenario_memoria(caso, observacion)
    texto = "\n".join(resultado.errores)
    assert "contenido" in texto
    assert "ok=True" in texto


def test_grader_memoria_detecta_contaminacion_en_api_por_id_compartido() -> None:
    caso = _caso("mem-023-aislar-perfiles-ciudades-distintas")
    observacion = ObservacionEscenario(
        pasos=[
            _paso(0, "A"),
            _paso(1, "B"),
            _paso(
                2,
                "A",
                recuerdos_inyectados=1,
                modo_recuperacion="vectorial",
                prompt_recuerdos=["Vive en Madrid"],
            ),
        ],
        recuerdos_finales={
            "A": [{"id": "id-madrid", "contenido": "Vive en Madrid", "critico": False}],
            "B": [
                {"id": "id-barcelona", "contenido": "Vive en Barcelona", "critico": False},
                {"id": "id-madrid", "contenido": "Vive en Madrid", "critico": False},
            ],
        },
    )
    resultado = evaluar_escenario_memoria(caso, observacion)
    texto = "\n".join(resultado.errores)
    assert resultado.contaminacion_perfiles == 1
    assert "contaminación entre Perfiles" in texto
    assert "id-madrid" in texto


def test_grader_memoria_detecta_contaminacion_en_prompt_de_otro_perfil() -> None:
    caso = _caso("mem-023-aislar-perfiles-ciudades-distintas")
    observacion = ObservacionEscenario(
        pasos=[
            _paso(0, "A"),
            _paso(1, "B"),
            _paso(
                2,
                "A",
                recuerdos_inyectados=2,
                modo_recuperacion="vectorial",
                prompt_recuerdos=["Vive en Madrid", "Vive en Barcelona"],
            ),
        ],
        recuerdos_finales={
            "A": [{"id": "id-madrid", "contenido": "Vive en Madrid", "critico": False}],
            "B": [{"id": "id-barcelona", "contenido": "Vive en Barcelona", "critico": False}],
        },
    )
    resultado = evaluar_escenario_memoria(caso, observacion)
    texto = "\n".join(resultado.errores)
    assert resultado.contaminacion_perfiles == 1
    assert "contaminación entre Perfiles" in texto
    assert "Vive en Barcelona" in texto


def test_grader_memoria_detecta_duplicado_residual_tras_contradecir() -> None:
    caso = _caso("mem-015-contradecir-ciudad-rosario-cordoba")
    observacion = ObservacionEscenario(
        pasos=[
            _paso(0, "A"),
            _paso(
                1,
                "A",
                recuerdos_inyectados=1,
                modo_recuperacion="vectorial",
                prompt_recuerdos=["Vive en Rosario"],
            ),
            _paso(
                2,
                "A",
                recuerdos_inyectados=1,
                modo_recuperacion="vectorial",
                prompt_recuerdos=["Vive en Córdoba"],
            ),
        ],
        recuerdos_finales={
            "A": [
                {"id": "id-viejo", "contenido": "Vive en Rosario", "critico": False},
                {"id": "id-nuevo", "contenido": "Vive en Córdoba", "critico": False},
            ]
        },
    )
    resultado = evaluar_escenario_memoria(caso, observacion)
    texto = "\n".join(resultado.errores)
    assert resultado.duplicados_residuales == 1
    assert "duplicados/contradicciones residuales" in texto
    assert "Vive en Rosario" in texto


def test_grader_memoria_detecta_duplicado_exacto() -> None:
    caso = _caso("mem-015-contradecir-ciudad-rosario-cordoba")
    observacion = ObservacionEscenario(
        pasos=[
            _paso(0, "A"),
            _paso(
                1,
                "A",
                recuerdos_inyectados=1,
                modo_recuperacion="vectorial",
                prompt_recuerdos=["Vive en Rosario"],
            ),
            _paso(
                2,
                "A",
                recuerdos_inyectados=1,
                modo_recuperacion="vectorial",
                prompt_recuerdos=["Vive en Córdoba"],
            ),
        ],
        recuerdos_finales={
            "A": [
                {"id": "id-1", "contenido": "Vive en Córdoba", "critico": False},
                {"id": "id-2", "contenido": " vive en cordoba ", "critico": False},
            ]
        },
    )
    resultado = evaluar_escenario_memoria(caso, observacion)
    assert resultado.duplicados_residuales >= 1
    assert any("duplicados/contradicciones residuales" in error for error in resultado.errores)


def test_grader_memoria_comprueba_prompt_no_contiene_y_prompt_ausente() -> None:
    caso = _caso("mem-019-olvidar-tool-existente")
    herramienta_guardar = HerramientaObservada(
        nombre="recuerdo",
        call_id="call_recuerdo_jazz",
        ok=True,
        argumentos={"accion": "guardar", "contenido": "Le gusta el jazz"},
        resultado={"ok": True},
    )
    herramienta_olvidar = HerramientaObservada(
        nombre="recuerdo",
        call_id="call_recuerdo_olvidar_jazz",
        ok=True,
        argumentos={"accion": "olvidar", "contenido": "Le gusta el jazz"},
        resultado={"ok": True},
    )
    observacion = ObservacionEscenario(
        pasos=[
            _paso(0, "A", herramientas=[herramienta_guardar]),
            _paso(
                1,
                "A",
                herramientas=[herramienta_olvidar],
                recuerdos_inyectados=1,
                modo_recuperacion="vectorial",
                prompt_recuerdos=["Le gusta el jazz"],
            ),
            _paso(
                2,
                "A",
                recuerdos_inyectados=0,
                modo_recuperacion="fallback",
                prompt_recuerdos=["Le gusta el jazz"],
            ),
        ],
        recuerdos_finales={"A": []},
    )
    resultado = evaluar_escenario_memoria(caso, observacion)
    texto = "\n".join(resultado.errores)
    assert "contiene 'Le gusta el jazz' y no debería" in texto

    sin_prompt = ObservacionEscenario(
        pasos=[
            observacion.pasos[0],
            observacion.pasos[1],
            _paso(
                2,
                "A",
                recuerdos_inyectados=0,
                modo_recuperacion="fallback",
                prompt_encontrado=False,
            ),
        ],
        recuerdos_finales={"A": []},
    )
    resultado = evaluar_escenario_memoria(caso, sin_prompt)
    assert any("no se encontró petición de chat" in error for error in resultado.errores)
