"""Pruebas unitarias del grader determinista de tool calling."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from evals import go_real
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


def _observacion_notas_web() -> ObservacionTurno:
    return ObservacionTurno(
        eventos=[
            {"type": "browser.action", "url": "https://example.com"},
            {"type": "assistant.done", "status": "completado", "text": "Listo, guardé tu nota."},
        ],
        estado="ok",
        error=None,
        turn_metrics={"estado": "completado", "pasos_herramientas": 2},
        texto_final="Listo, guardé tu nota.",
        herramientas=[
            HerramientaObservada(
                nombre="notas",
                call_id="c1",
                ok=True,
                argumentos={"accion": "crear", "contenido": "Comprar pan."},
            ),
            HerramientaObservada(
                nombre="abrir_web",
                call_id="c2",
                ok=True,
                argumentos={"url": "https://example.com"},
            ),
        ],
        consultar_api=lambda metodo, ruta: (200, '[{"contenido":"Comprar pan."}]'),
    )


def _caso_notas_web() -> dict[str, Any]:
    return {
        "id": "tc-real-notas-web",
        "categoria": "multi_herramienta",
        "esperado": {
            "herramientas": [
                {
                    "nombre": "notas",
                    "argumentos": {"accion": "crear", "contenido": "comprar pan"},
                    "resultado": {"ok": True},
                },
                {
                    "nombre": "abrir_web",
                    "argumentos": {"url": "https://example.com"},
                    "resultado": {"ok": True},
                },
            ],
            "sin_herramientas": False,
            "estado_turno": "completado",
            "pasos_min": 3,
            "pasos_max": 4,
            "texto_no_vacio": True,
            "texto_contiene": ["nota", "página"],
            "efectos": [
                {
                    "tipo": "api",
                    "metodo": "GET",
                    "ruta": "/api/notes",
                    "contiene": "comprar pan",
                    "no_contiene": "leche",
                },
                {
                    "tipo": "evento",
                    "evento": "browser.action",
                    "iguales": {"url": "https://example.com"},
                },
            ],
        },
    }


def test_grader_real_tool_calling_relaja_solo_texto_literal_y_pasos_min() -> None:
    caso = _caso_notas_web()
    observacion = _observacion_notas_web()
    # El grader literal (modo fake) sigue marcando pasos_min, argumento, texto y API.
    literal = evaluar_caso(caso, observacion)
    assert any("pasos: esperado al menos 3" in error for error in literal)
    assert any("argumento 'contenido'" in error for error in literal)
    assert any("no contiene 'página'" in error for error in literal)
    assert any("/api/notes no contiene 'comprar pan'" in error for error in literal)

    assert go_real.evaluar_caso_tool_equivalente(caso, observacion) == []

    # La pista libre acepta paráfrasis por claves (misma regla que Memoria).
    parafraseada = _observacion_notas_web()
    parafraseada = ObservacionTurno(
        eventos=parafraseada.eventos,
        estado=parafraseada.estado,
        error=parafraseada.error,
        turn_metrics=parafraseada.turn_metrics,
        texto_final=parafraseada.texto_final,
        herramientas=[
            HerramientaObservada(
                nombre="notas",
                call_id="c1",
                ok=True,
                argumentos={"accion": "crear", "contenido": "Anotar comprar pan integral"},
            ),
            *parafraseada.herramientas[1:],
        ],
        consultar_api=parafraseada.consultar_api,
    )
    assert go_real.evaluar_caso_tool_equivalente(caso, parafraseada) == []

    # texto_no_vacio y pasos_max siguen estrictos.
    sin_texto = ObservacionTurno(
        eventos=[
            {"type": "browser.action", "url": "https://example.com"},
            {"type": "assistant.done", "status": "completado", "text": "  "},
        ],
        estado="ok",
        error=None,
        turn_metrics={"estado": "completado", "pasos_herramientas": 5},
        texto_final="  ",
        herramientas=observacion.herramientas,
        consultar_api=observacion.consultar_api,
    )
    errores = go_real.evaluar_caso_tool_equivalente(caso, sin_texto)
    assert any("texto no vacío" in error for error in errores)
    assert any("pasos: esperado como máximo 4" in error for error in errores)


def test_grader_real_tool_calling_mantiene_estricto_herramientas_argumentos_y_errores() -> None:
    caso = _caso_notas_web()
    base = _observacion_notas_web()

    def con_herramientas(herramientas: list[HerramientaObservada]) -> ObservacionTurno:
        return ObservacionTurno(
            eventos=base.eventos,
            estado="ok",
            error=None,
            turn_metrics=base.turn_metrics,
            texto_final=base.texto_final,
            herramientas=herramientas,
            consultar_api=base.consultar_api,
        )

    # Herramienta equivocada.
    nota = base.herramientas[0]
    equivocada = con_herramientas(
        [
            HerramientaObservada(
                nombre="listas",
                call_id="c1",
                ok=True,
                argumentos={"accion": "crear", "nombre": "comprar pan"},
            ),
            base.herramientas[1],
        ]
    )
    assert any(
        "Herramientas" in error for error in go_real.evaluar_caso_tool_equivalente(caso, equivocada)
    )

    # Argumento numérico / enum distinto.
    caso_temporizador = _caso(
        {
            "herramientas": [
                {
                    "nombre": "temporizador",
                    "argumentos": {"accion": "crear", "duracion_segundos": 300},
                    "resultado": {"ok": True},
                }
            ],
            "sin_herramientas": False,
            "estado_turno": "completado",
            "pasos_max": 2,
            "texto_no_vacio": True,
        }
    )
    for argumentos in (
        {"accion": "crear", "duracion_segundos": 301},
        {"accion": "listar", "duracion_segundos": 300},
    ):
        obs = ObservacionTurno(
            eventos=base.eventos,
            estado="ok",
            error=None,
            turn_metrics={"estado": "completado", "pasos_herramientas": 2},
            texto_final="Listo.",
            herramientas=[
                HerramientaObservada(
                    nombre="temporizador", call_id="c1", ok=True, argumentos=argumentos
                )
            ],
        )
        assert go_real.evaluar_caso_tool_equivalente(caso_temporizador, obs)

    # Código de error distinto y esquema inválido.
    caso_error = _caso(
        {
            "herramientas": [
                {
                    "nombre": "notas",
                    "argumentos": {"accion": "borrar", "contenido": "x"},
                    "resultado": {"ok": False, "error": "nota_no_encontrada"},
                }
            ],
            "sin_herramientas": False,
            "estado_turno": "completado",
            "pasos_max": 2,
            "texto_no_vacio": True,
        }
    )
    obs_codigo = ObservacionTurno(
        eventos=base.eventos,
        estado="ok",
        error=None,
        turn_metrics={"estado": "completado", "pasos_herramientas": 2},
        texto_final="Listo.",
        herramientas=[
            HerramientaObservada(
                nombre="notas",
                call_id="c1",
                ok=False,
                error="otro_codigo",
                argumentos={"accion": "borrar", "contenido": "x"},
            )
        ],
    )
    assert any(
        "código de error esperado" in error
        for error in go_real.evaluar_caso_tool_equivalente(caso_error, obs_codigo)
    )
    obs_esquema = ObservacionTurno(
        eventos=base.eventos,
        estado="ok",
        error=None,
        turn_metrics={"estado": "completado", "pasos_herramientas": 2},
        texto_final="Listo.",
        herramientas=[
            HerramientaObservada(
                nombre="notas",
                call_id="c1",
                ok=False,
                error="nota_no_encontrada",
                argumentos={"accion": "borrar", "contenido": "x", "extra": 1},
            )
        ],
    )
    assert any(
        "argumentos inválidos contra el esquema" in error
        for error in go_real.evaluar_caso_tool_equivalente(caso_error, obs_esquema)
    )

    # Efectos faltantes: API, evento, log y herramientas ofrecidas.
    efectos = _caso_notas_web()
    efectos["esperado"]["efectos"].extend(
        [
            {
                "tipo": "evento",
                "evento": "browser.action",
                "iguales": {"url": "https://otra.example"},
            },
            {"tipo": "log", "evento": "tool_limit_reached", "iguales": {"max_iterations": 5}},
            {"tipo": "herramientas_ofrecidas_incluye", "herramientas": ["buscar_web"]},
        ]
    )
    obs_sin_efectos = ObservacionTurno(
        eventos=[{"type": "assistant.done", "status": "completado", "text": "Listo."}],
        estado="ok",
        error=None,
        turn_metrics={"estado": "completado", "pasos_herramientas": 2},
        texto_final="Listo.",
        herramientas=base.herramientas,
        consultar_api=lambda metodo, ruta: (200, '[{"contenido":"leche"}]'),
        herramientas_ofrecidas=["notas"],
        logs=[],
    )
    errores = go_real.evaluar_caso_tool_equivalente(efectos, obs_sin_efectos)
    assert any("/api/notes no contiene 'comprar pan'" in error for error in errores)
    assert any("/api/notes no debería contener 'leche'" in error for error in errores)
    assert any("browser.action" in error for error in errores)
    assert any("tool_limit_reached" in error for error in errores)
    assert any("buscar_web" in error for error in errores)
    assert nota.nombre == "notas"


def test_grader_real_tool_calling_acepta_representacion_valida_alternativa_de_texto_libre() -> None:
    caso = _caso(
        {
            "herramientas": [
                {
                    "nombre": "listas",
                    "argumentos": {"accion": "anadir", "nombre": "compra", "texto": "leche"},
                    "resultado": {"ok": True},
                }
            ],
            "sin_herramientas": False,
            "estado_turno": "completado",
            "pasos_max": 2,
            "texto_no_vacio": True,
        }
    )
    observacion = ObservacionTurno(
        eventos=[{"type": "assistant.done", "status": "completado", "text": "Listo."}],
        estado="ok",
        error=None,
        turn_metrics={"estado": "completado", "pasos_herramientas": 2},
        texto_final="Listo.",
        herramientas=[
            HerramientaObservada(
                nombre="listas",
                call_id="c1",
                ok=True,
                argumentos={
                    "accion": "anadir",
                    "lista_id": "00000000-0000-4000-8000-000000000000",
                    "texto": "Leche",
                },
            )
        ],
    )
    assert go_real.evaluar_caso_tool_equivalente(caso, observacion) == []
    # Si la pista está presente con un valor de texto libre incorrecto, falla.
    con_texto_erroneo = ObservacionTurno(
        eventos=observacion.eventos,
        estado="ok",
        error=None,
        turn_metrics=observacion.turn_metrics,
        texto_final=observacion.texto_final,
        herramientas=[
            HerramientaObservada(
                nombre="listas",
                call_id="c1",
                ok=True,
                argumentos={
                    "accion": "anadir",
                    "lista_id": "00000000-0000-4000-8000-000000000000",
                    "texto": "café",
                },
            )
        ],
    )
    assert any(
        "argumento 'texto'" in error
        for error in go_real.evaluar_caso_tool_equivalente(caso, con_texto_erroneo)
    )


def test_grader_real_tool_calling_relaja_web_sources_a_fuentes_http_reales() -> None:
    caso = _caso(
        {
            "herramientas": [
                {
                    "nombre": "buscar_web",
                    "argumentos": {"consulta": "precio del oro hoy"},
                    "resultado": {"ok": True},
                }
            ],
            "sin_herramientas": False,
            "estado_turno": "completado",
            "pasos_max": 2,
            "texto_no_vacio": True,
            "efectos": [
                {
                    "tipo": "evento",
                    "evento": "web.sources",
                    "iguales": {"call_id": "call_buscar_web_1"},
                    "contiene": [
                        "https://example.com/oro",
                        "https://example.com/mercado",
                    ],
                }
            ],
        }
    )

    def observacion_con_fuentes(fuentes: list[dict[str, str]]) -> ObservacionTurno:
        return ObservacionTurno(
            eventos=[
                {"type": "web.sources", "call_id": "call_real_9", "fuentes": fuentes},
                {"type": "assistant.done", "status": "completado", "text": "Listo."},
            ],
            estado="ok",
            error=None,
            turn_metrics={"estado": "completado", "pasos_herramientas": 2},
            texto_final="Listo.",
            herramientas=[
                HerramientaObservada(
                    nombre="buscar_web",
                    call_id="call_real_9",
                    ok=True,
                    argumentos={"consulta": "precio del oro"},
                )
            ],
        )

    real = observacion_con_fuentes(
        [{"titulo": "Oro hoy", "url": "https://noticias.example/oro-hoy"}]
    )
    assert evaluar_caso(caso, real)  # el literal exige call_id y URLs del guion fake
    assert go_real.evaluar_caso_tool_equivalente(caso, real) == []

    sin_url = observacion_con_fuentes([{"titulo": "Oro hoy", "url": "ftp://no-web"}])
    errores = go_real.evaluar_caso_tool_equivalente(caso, sin_url)
    assert any("web.sources" in error for error in errores)
