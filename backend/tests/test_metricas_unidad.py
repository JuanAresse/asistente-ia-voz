from typing import Any

import pytest

from app.observability.metricas import MetricasTurno, UsoTokens


class RelojFalso:
    def __init__(self) -> None:
        self.ahora = 100.0

    def __call__(self) -> float:
        return self.ahora

    def avanzar(self, milisegundos: float) -> None:
        self.ahora += milisegundos / 1000.0


def test_metricas_calcula_marcas_y_duraciones_por_etapa() -> None:
    reloj = RelojFalso()
    metricas = MetricasTurno(reloj=reloj)

    reloj.avanzar(120)
    metricas.marcar("stt_fin")
    reloj.avanzar(30)
    metricas.marcar("contexto_fin")
    reloj.avanzar(50)
    metricas.marcar("primer_delta_llm")
    reloj.avanzar(5)
    metricas.marcar("tts_inicio")
    reloj.avanzar(80)
    metricas.marcar("tts_listo")
    reloj.avanzar(1)
    metricas.marcar("primer_audio")
    reloj.avanzar(20)
    metricas.marcar("fin")

    # Las marcas son "la primera vez": no se pisan al repetirse.
    reloj.avanzar(500)
    metricas.marcar("fin")
    metricas.marcar("primer_delta_llm")

    resumen = metricas.resumen(estado="completado")

    assert resumen["t_audio_recibido"] == pytest.approx(0.0, abs=0.001)
    assert resumen["t_stt_fin"] == pytest.approx(120.0, abs=0.001)
    assert resumen["t_contexto_fin"] == pytest.approx(150.0, abs=0.001)
    assert resumen["t_primer_delta_llm"] == pytest.approx(200.0, abs=0.001)
    assert resumen["t_tts_inicio"] == pytest.approx(205.0, abs=0.001)
    assert resumen["t_tts_listo"] == pytest.approx(285.0, abs=0.001)
    assert resumen["t_primer_audio"] == pytest.approx(286.0, abs=0.001)
    assert resumen["t_fin"] == pytest.approx(306.0, abs=0.001)

    assert resumen["stt_ms"] == pytest.approx(120.0, abs=0.001)
    assert resumen["contexto_ms"] == pytest.approx(30.0, abs=0.001)
    assert resumen["primer_delta_ms"] == pytest.approx(50.0, abs=0.001)
    assert resumen["tts_ms"] == pytest.approx(80.0, abs=0.001)
    assert resumen["primer_audio_ms"] == pytest.approx(286.0, abs=0.001)
    assert resumen["total_ms"] == pytest.approx(306.0, abs=0.001)
    assert resumen["estado"] == "completado"
    assert resumen["error_code"] is None
    assert resumen["modo_recuperacion"] == "ninguna"
    assert resumen["recuerdos_inyectados"] == 0


def test_metricas_tolera_etapas_ausentes_y_registra_herramientas() -> None:
    reloj = RelojFalso()
    metricas = MetricasTurno(reloj=reloj)

    reloj.avanzar(10)
    metricas.iniciar_herramienta(call_id="call_1", nombre="hora_fecha")
    reloj.avanzar(25)
    metricas.finalizar_herramienta(call_id="call_1", ok=True)
    reloj.avanzar(5)
    metricas.iniciar_herramienta(call_id="call_2", nombre="clima")
    reloj.avanzar(4)
    metricas.contar_paso()
    metricas.contar_paso()
    metricas.anotar_recuperacion(recuerdos=3, modo="vectorial")
    reloj.avanzar(3)
    metricas.marcar("fin")

    resumen = metricas.resumen(estado="interrumpido")

    assert resumen["estado"] == "interrumpido"
    assert resumen["t_stt_fin"] is None
    assert resumen["stt_ms"] is None
    assert resumen["contexto_ms"] is None
    assert resumen["primer_delta_ms"] is None
    assert resumen["tts_ms"] is None
    assert resumen["primer_audio_ms"] is None
    assert resumen["total_ms"] == pytest.approx(47.0, abs=0.001)
    assert resumen["pasos_herramientas"] == 2
    assert resumen["recuerdos_inyectados"] == 3
    assert resumen["modo_recuperacion"] == "vectorial"
    assert resumen["herramientas"] == [
        {
            "nombre": "hora_fecha",
            "call_id": "call_1",
            "ok": True,
            "error": None,
            "t_inicio": pytest.approx(10.0, abs=0.001),
            "t_fin": pytest.approx(35.0, abs=0.001),
            "duracion_ms": pytest.approx(25.0, abs=0.001),
        },
        {
            "nombre": "clima",
            "call_id": "call_2",
            "ok": None,
            "error": None,
            "t_inicio": pytest.approx(40.0, abs=0.001),
            "t_fin": None,
            "duracion_ms": None,
        },
    ]


def test_metricas_acumula_uso_por_operacion_y_distingue_no_disponible() -> None:
    metricas = MetricasTurno(reloj=lambda: 0.0)
    metricas.sumar_uso("chat", UsoTokens(entrada_tokens=11, salida_tokens=7, total_tokens=18))
    metricas.sumar_uso("chat", UsoTokens(entrada_tokens=4, salida_tokens=2, total_tokens=6))
    metricas.sumar_uso("embeddings", UsoTokens(entrada_tokens=2, total_tokens=2))
    metricas.sumar_uso("tts", None)

    uso = metricas.resumen(estado="completado")["uso"]

    assert uso["disponible"] is True
    assert uso["llamadas"] == 4
    assert uso["llamadas_con_uso"] == 3
    assert uso["entrada_tokens"] == 17
    assert uso["salida_tokens"] == 9
    assert uso["total_tokens"] == 26
    assert uso["por_operacion"]["chat"] == {
        "llamadas": 2,
        "llamadas_con_uso": 2,
        "entrada_tokens": 15,
        "salida_tokens": 9,
        "total_tokens": 24,
    }
    assert uso["por_operacion"]["embeddings"] == {
        "llamadas": 1,
        "llamadas_con_uso": 1,
        "entrada_tokens": 2,
        "salida_tokens": None,
        "total_tokens": 2,
    }
    assert uso["por_operacion"]["tts"] == {
        "llamadas": 1,
        "llamadas_con_uso": 0,
        "entrada_tokens": None,
        "salida_tokens": None,
        "total_tokens": None,
    }


def test_metricas_sin_uso_reporta_campos_en_null() -> None:
    metricas = MetricasTurno(reloj=lambda: 0.0)
    metricas.sumar_uso("stt", None)
    metricas.sumar_uso("chat", UsoTokens())

    uso = metricas.resumen(estado="fallido", error_code="clave_invalida")["uso"]

    assert uso["disponible"] is False
    assert uso["llamadas"] == 2
    assert uso["llamadas_con_uso"] == 0
    assert uso["entrada_tokens"] is None
    assert uso["salida_tokens"] is None
    assert uso["total_tokens"] is None
    for operacion in ("stt", "chat"):
        assert uso["por_operacion"][operacion]["llamadas"] == 1
        assert uso["por_operacion"][operacion]["llamadas_con_uso"] == 0
        assert uso["por_operacion"][operacion]["entrada_tokens"] is None
        assert uso["por_operacion"][operacion]["salida_tokens"] is None
        assert uso["por_operacion"][operacion]["total_tokens"] is None


@pytest.mark.parametrize(
    ("usage", "esperado"),
    [
        (
            {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18},
            UsoTokens(entrada_tokens=11, salida_tokens=7, total_tokens=18),
        ),
        (
            {"input_tokens": 3, "output_tokens": 2, "total_tokens": 5},
            UsoTokens(entrada_tokens=3, salida_tokens=2, total_tokens=5),
        ),
        (
            {"prompt_tokens": 2, "total_tokens": 2},
            UsoTokens(entrada_tokens=2, salida_tokens=None, total_tokens=2),
        ),
        (
            {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            UsoTokens(entrada_tokens=0, salida_tokens=0, total_tokens=0),
        ),
        ({"type": "duration", "seconds": 2.5}, None),
        (None, None),
        ({}, None),
    ],
)
def test_uso_tokens_desde_traduce_usage_y_no_inventa_campos(
    usage: Any, esperado: UsoTokens | None
) -> None:
    assert UsoTokens.desde(usage) == esperado
