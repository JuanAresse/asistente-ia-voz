"""Pruebas unitarias del grader determinista de tool calling."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from evals.grader import HerramientaObservada, ObservacionTurno, evaluar_caso


def _caso(esperado: dict[str, Any]) -> dict[str, Any]:
    return {"id": "caso-grader", "categoria": "una_herramienta", "esperado": esperado}


def _esperado_base(**cambios: Any) -> dict[str, Any]:
    esperado: dict[str, Any] = {
        "herramientas": [
            {
                "nombre": "notas",
                "argumentos": {"accion": "crear", "contenido": "x"},
                "resultado": {"ok": True},
            }
        ],
        "sin_herramientas": False,
        "estado_turno": "completado",
        "pasos_min": 2,
        "pasos_max": 2,
        "texto_no_vacio": True,
    }
    esperado.update(cambios)
    return esperado


def _observacion(
    *,
    eventos: Sequence[dict[str, Any]] | None = None,
    turn_metrics: dict[str, Any] | None = None,
    texto: str | None = "Listo, hecho.",
    herramientas: Sequence[HerramientaObservada] | None = None,
    consultar_api: Callable[[str, str], tuple[int, str]] | None = None,
    herramientas_ofrecidas: Sequence[str] | None = None,
    logs: Sequence[dict[str, Any]] = (),
) -> ObservacionTurno:
    return ObservacionTurno(
        eventos=eventos
        if eventos is not None
        else [
            {"type": "assistant.done", "status": "completado", "text": texto or ""},
        ],
        estado="ok",
        error=None,
        turn_metrics=turn_metrics
        if turn_metrics is not None
        else {"estado": "completado", "pasos_herramientas": 2},
        texto_final=texto,
        herramientas=herramientas
        if herramientas is not None
        else [
            HerramientaObservada(
                nombre="notas",
                call_id="call_1",
                ok=True,
                argumentos={"accion": "crear", "contenido": "x"},
            )
        ],
        consultar_api=consultar_api,
        herramientas_ofrecidas=herramientas_ofrecidas,
        logs=logs,
    )


def test_grader_acepta_efectos_de_evento_api_herramientas_ofrecidas_y_log() -> None:
    esperado = _esperado_base(
        texto_contiene=["Listo", "hecho"],
        efectos=[
            {
                "tipo": "evento",
                "evento": "browser.action",
                "iguales": {"url": "https://example.com"},
            },
            {
                "tipo": "evento",
                "evento": "web.sources",
                "contiene": ["https://example.com/oro"],
            },
            {
                "tipo": "api",
                "metodo": "GET",
                "ruta": "/api/notes",
                "contiene": ["x"],
                "no_contiene": ["y"],
            },
            {
                "tipo": "herramientas_ofrecidas_incluye",
                "herramientas": ["notas", "buscar_web"],
            },
            {
                "tipo": "herramientas_ofrecidas_no_incluye",
                "herramientas": ["recuerdo"],
            },
            {"tipo": "log", "evento": "tool_limit_reached", "iguales": {"max_iterations": 5}},
        ],
    )
    eventos: list[dict[str, Any]] = [
        {"type": "tool.activity", "phase": "start", "tool": "notas"},
        {"type": "browser.action", "url": "https://example.com"},
        {
            "type": "web.sources",
            "fuentes": [{"titulo": "Oro", "url": "https://example.com/oro"}],
        },
        {"type": "assistant.done", "status": "completado", "text": "Listo, hecho."},
    ]
    observacion = _observacion(
        eventos=eventos,
        consultar_api=lambda metodo, ruta: (200, '[{"contenido":"x"}]'),
        herramientas_ofrecidas=["notas", "hora_fecha", "buscar_web"],
        logs=[{"event": "tool_limit_reached", "max_iterations": 5}],
    )
    assert evaluar_caso(_caso(esperado), observacion) == []


def test_grader_falla_si_falta_efecto_de_herramientas_ofrecidas() -> None:
    no_incluye = _esperado_base(
        efectos=[{"tipo": "herramientas_ofrecidas_no_incluye", "herramientas": ["buscar_web"]}]
    )
    errores = evaluar_caso(
        _caso(no_incluye),
        _observacion(herramientas_ofrecidas=["notas", "buscar_web"]),
    )
    assert any("buscar_web" in error and "no debería" in error for error in errores)

    incluye = _esperado_base(
        efectos=[{"tipo": "herramientas_ofrecidas_incluye", "herramientas": ["buscar_web"]}]
    )
    errores = evaluar_caso(_caso(incluye), _observacion(herramientas_ofrecidas=["notas"]))
    assert any("buscar_web" in error and "debería" in error for error in errores)

    errores = evaluar_caso(_caso(incluye), _observacion(herramientas_ofrecidas=None))
    assert any("sin registro de herramientas ofrecidas" in error for error in errores)


def test_grader_falla_si_falta_log_esperado() -> None:
    esperado = _esperado_base(
        efectos=[{"tipo": "log", "evento": "tool_limit_reached", "iguales": {"max_iterations": 5}}]
    )
    errores = evaluar_caso(_caso(esperado), _observacion(logs=[]))
    assert any("tool_limit_reached" in error for error in errores)

    errores = evaluar_caso(
        _caso(esperado),
        _observacion(logs=[{"event": "tool_limit_reached", "max_iterations": 4}]),
    )
    assert any("tool_limit_reached" in error for error in errores)


def test_grader_falla_si_evento_o_api_no_cumplen_contiene_o_no_contiene() -> None:
    esperado = _esperado_base(
        efectos=[
            {
                "tipo": "evento",
                "evento": "web.sources",
                "contiene": ["https://example.com/oro"],
            },
            {
                "tipo": "api",
                "metodo": "GET",
                "ruta": "/api/notes",
                "contiene": ["x"],
                "no_contiene": ["y"],
            },
        ]
    )
    eventos: list[dict[str, Any]] = [
        {"type": "web.sources", "fuentes": [{"url": "https://example.com/otra"}]},
        {"type": "assistant.done", "status": "completado", "text": "Listo, hecho."},
    ]
    errores = evaluar_caso(
        _caso(esperado),
        _observacion(
            eventos=eventos,
            consultar_api=lambda metodo, ruta: (200, '[{"contenido":"x y"}]'),
        ),
    )
    assert any("web.sources" in error for error in errores)
    assert any("no debería contener 'y'" in error for error in errores)


def test_grader_valida_argumentos_aunque_el_resultado_sea_error_estructurado() -> None:
    esperado = _esperado_base(
        herramientas=[
            {
                "nombre": "notas",
                "argumentos": {"accion": "borrar", "contenido": "x"},
                "resultado": {"ok": False, "error": "nota_no_encontrada"},
            }
        ]
    )
    observada = HerramientaObservada(
        nombre="notas",
        call_id="call_1",
        ok=False,
        error="nota_no_encontrada",
        argumentos={"accion": "borrar", "contenido": "x", "extra": "no permitido"},
    )
    errores = evaluar_caso(
        _caso(esperado),
        _observacion(
            herramientas=[observada], turn_metrics={"estado": "completado", "pasos_herramientas": 2}
        ),
    )
    assert any("argumentos inválidos contra el esquema" in error for error in errores)

    esperado_invalido = _esperado_base(
        herramientas=[
            {
                "nombre": "notas",
                "argumentos": {"accion": "desconocida"},
                "resultado": {"ok": False, "error": "argumentos_invalidos"},
            }
        ]
    )
    observada_invalida = HerramientaObservada(
        nombre="notas",
        call_id="call_1",
        ok=False,
        error="argumentos_invalidos",
        argumentos={"accion": "desconocida"},
    )
    assert (
        evaluar_caso(
            _caso(esperado_invalido),
            _observacion(herramientas=[observada_invalida]),
        )
        == []
    )


def test_grader_falla_por_orden_codigo_de_error_pasos_y_texto() -> None:
    esperado = _esperado_base(
        herramientas=[
            {
                "nombre": "notas",
                "argumentos": {"accion": "crear", "contenido": "x"},
                "resultado": {"ok": True},
            },
            {
                "nombre": "hora_fecha",
                "argumentos": {},
                "resultado": {"ok": True},
            },
        ],
        pasos_max=2,
        texto_contiene=["inexistente"],
    )
    observacion = _observacion(
        herramientas=[
            HerramientaObservada(nombre="hora_fecha", call_id="c1", ok=True, argumentos={})
        ],
        texto="Otra cosa.",
    )
    errores = evaluar_caso(_caso(esperado), observacion)
    assert any("Herramientas: esperadas" in error for error in errores)
    assert any("no se ejecutó" in error for error in errores)
    assert any("no contiene 'inexistente'" in error for error in errores)

    esperado_error = _esperado_base(
        herramientas=[
            {
                "nombre": "notas",
                "argumentos": {"accion": "borrar", "contenido": "x"},
                "resultado": {"ok": False, "error": "nota_no_encontrada"},
            }
        ],
        pasos_max=1,
    )
    observada = HerramientaObservada(
        nombre="notas",
        call_id="call_1",
        ok=False,
        error="otro_codigo",
        argumentos={"accion": "borrar", "contenido": "x"},
    )
    errores = evaluar_caso(
        _caso(esperado_error),
        _observacion(
            herramientas=[observada], turn_metrics={"estado": "completado", "pasos_herramientas": 2}
        ),
    )
    assert any("código de error esperado" in error for error in errores)
    assert any("pasos: esperado como máximo 1" in error for error in errores)
