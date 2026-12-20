import json
import uuid

import pytest

from app.domain.recuerdos import (
    OperacionRecuerdo,
    RecuerdoDominio,
    aplicar_plan,
    coincidencia_textual,
    es_critico,
    estimar_tokens,
    limpiar_contenido,
    normalizar_contenido,
    planificar_operacion,
    seleccionar_por_presupuesto,
    similitud_coseno,
)
from app.services.memoria import parsear_operaciones

ID_EXISTENTE = uuid.UUID("11111111-1111-4111-8111-111111111111")
ID_NUEVO = uuid.UUID("22222222-2222-4222-8222-222222222222")


def recuerdo(
    contenido: str,
    *,
    embedding: tuple[float, ...] | None = None,
    critico: bool = False,
    id: uuid.UUID = ID_EXISTENTE,
) -> RecuerdoDominio:
    return RecuerdoDominio(
        id=id,
        contenido=contenido,
        embedding=embedding,
        critico=critico,
    )


@pytest.mark.parametrize(
    ("entrada", "esperada"),
    [
        ("  Le gusta el CAFÉ.  ", "le gusta el cafe"),
        ("¡Vive en   Madrid!", "vive en madrid"),
        ("Alérgico a los cacahuetes", "alergico a los cacahuetes"),
        ("user_name: Ana", "user name ana"),
        ("", ""),
    ],
)
def test_normalizar_contenido_removes_case_accents_punctuation_and_extra_spaces(
    entrada: str, esperada: str
) -> None:
    assert normalizar_contenido(entrada) == esperada


def test_limpiar_contenido_preserves_visible_text_and_collapses_spaces() -> None:
    assert limpiar_contenido("  El Usuario   vive en Madrid. ") == "El Usuario vive en Madrid."


def test_cosine_similarity_with_fixed_vectors() -> None:
    assert similitud_coseno([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert similitud_coseno([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert similitud_coseno([1.0, 1.0], [1.0, 1.0]) == pytest.approx(1.0)
    assert similitud_coseno([0.0, 0.0], [1.0, 0.0]) == 0.0
    with pytest.raises(ValueError):
        similitud_coseno([1.0], [1.0, 0.0])


def test_critical_memories_include_name_and_allergies() -> None:
    assert es_critico("El Usuario se llama Ana")
    assert es_critico("My name is Ana")
    assert es_critico("Es alérgico a los cacahuetes")
    assert es_critico("Allergic to peanuts")
    assert not es_critico("Le gusta el café")


def test_exact_normalized_duplicate_fuses_instead_of_creating() -> None:
    existentes = [recuerdo("Le gusta el café.", embedding=(1.0, 0.0))]
    plan = planificar_operacion(
        existentes,
        OperacionRecuerdo(accion="guardar", contenido="  le gusta el CAFE  "),
        umbral_similitud=0.8,
    )

    assert plan.accion == "fusionar"
    assert plan.id == ID_EXISTENTE
    assert plan.contenido == "Le gusta el café."
    resultado = aplicar_plan(existentes, plan, nuevo_id=ID_NUEVO)
    assert [r.id for r in resultado] == [ID_EXISTENTE]


def test_embedding_similarity_dedupes_above_configurable_threshold() -> None:
    existentes = [recuerdo("Vive en Madrid", embedding=(1.0, 0.0, 0.0))]
    operacion = OperacionRecuerdo(
        accion="guardar",
        contenido="Reside en Madrid",
        embedding=(0.95, 0.05, 0.0),
    )

    fusionado = planificar_operacion(existentes, operacion, umbral_similitud=0.8)
    assert fusionado.accion == "fusionar"
    assert fusionado.id == ID_EXISTENTE
    assert fusionado.contenido == "Reside en Madrid"

    separado = planificar_operacion(existentes, operacion, umbral_similitud=0.999)
    assert separado.accion == "crear"
    assert separado.id is None
    resultado = aplicar_plan(existentes, separado, nuevo_id=ID_NUEVO)
    assert len(resultado) == 2
    assert [r.id for r in resultado] == [ID_EXISTENTE, ID_NUEVO]


def test_contradiction_with_similar_embedding_updates_existing_memory() -> None:
    existentes = [recuerdo("Le gusta el café", embedding=(1.0, 0.0, 0.0))]
    plan = planificar_operacion(
        existentes,
        OperacionRecuerdo(
            accion="guardar",
            contenido="No le gusta el café",
            embedding=(0.97, 0.03, 0.0),
        ),
        umbral_similitud=0.85,
    )

    assert plan.accion == "fusionar"
    assert plan.id == ID_EXISTENTE
    resultado = aplicar_plan(existentes, plan, nuevo_id=ID_NUEVO)
    assert len(resultado) == 1
    assert resultado[0].id == ID_EXISTENTE
    assert resultado[0].contenido == "No le gusta el café"


def test_update_operation_resolves_by_id_old_content_or_similarity() -> None:
    existentes = [
        recuerdo("Vive en Madrid", embedding=(1.0, 0.0, 0.0)),
        recuerdo("Trabaja en Barcelona", embedding=(0.0, 1.0, 0.0), id=ID_NUEVO),
    ]

    por_id = planificar_operacion(
        existentes,
        OperacionRecuerdo(accion="actualizar", id=ID_NUEVO, contenido="Trabaja en Sevilla"),
        umbral_similitud=0.8,
    )
    assert por_id.accion == "actualizar"
    assert por_id.id == ID_NUEVO
    assert por_id.contenido == "Trabaja en Sevilla"

    por_anterior = planificar_operacion(
        existentes,
        OperacionRecuerdo(
            accion="actualizar",
            contenido_anterior="Vive en Madrid",
            contenido="Vive en Valencia",
        ),
        umbral_similitud=0.8,
    )
    assert por_anterior.accion == "actualizar"
    assert por_anterior.id == ID_EXISTENTE

    sin_objetivo = planificar_operacion(
        existentes,
        OperacionRecuerdo(accion="actualizar", contenido="Le gusta el cine"),
        umbral_similitud=0.8,
    )
    assert sin_objetivo.accion == "crear"


def test_update_with_same_content_is_no_change_but_marks_critical() -> None:
    existentes = [recuerdo("El Usuario se llama Ana", embedding=(1.0,), critico=False)]

    mismo = planificar_operacion(
        existentes,
        OperacionRecuerdo(
            accion="actualizar", id=ID_EXISTENTE, contenido="el usuario se llama ana"
        ),
        umbral_similitud=0.8,
    )
    assert mismo.accion == "actualizar"
    assert mismo.critico is True

    existentes_critico = [recuerdo("El Usuario se llama Ana", embedding=(1.0,), critico=True)]
    sin_cambio = planificar_operacion(
        existentes_critico,
        OperacionRecuerdo(
            accion="actualizar", id=ID_EXISTENTE, contenido="El Usuario se llama Ana"
        ),
        umbral_similitud=0.8,
    )
    assert sin_cambio.accion == "sin_cambio"


def test_forget_operation_resolves_by_id_content_embedding_or_lexical_fallback() -> None:
    existentes = [
        recuerdo("Vive en Madrid", embedding=(1.0, 0.0, 0.0)),
        recuerdo("Trabaja en Barcelona", embedding=(0.0, 1.0, 0.0), id=ID_NUEVO),
    ]

    por_id = planificar_operacion(existentes, OperacionRecuerdo(accion="olvidar", id=ID_NUEVO), 0.8)
    assert por_id.accion == "olvidar"
    assert por_id.id == ID_NUEVO
    assert [r.id for r in aplicar_plan(existentes, por_id)] == [ID_EXISTENTE]

    por_texto = planificar_operacion(
        existentes, OperacionRecuerdo(accion="olvidar", contenido="vive en madrid"), 0.8
    )
    assert por_texto.accion == "olvidar"
    assert por_texto.id == ID_EXISTENTE

    por_vector = planificar_operacion(
        existentes,
        OperacionRecuerdo(
            accion="olvidar",
            contenido="Reside en la capital",
            embedding=(0.99, 0.01, 0.0),
        ),
        0.8,
    )
    assert por_vector.accion == "olvidar"
    assert por_vector.id == ID_EXISTENTE

    lexical = planificar_operacion(
        existentes,
        OperacionRecuerdo(accion="olvidar", contenido="Madrid"),
        0.8,
    )
    assert lexical.accion == "olvidar"
    assert lexical.id == ID_EXISTENTE

    inexistente = planificar_operacion(
        existentes,
        OperacionRecuerdo(accion="olvidar", contenido="Le gusta el cine"),
        0.8,
    )
    assert inexistente.accion == "sin_cambio"


def test_lexical_matching_handles_common_explicit_forget_phrasing() -> None:
    assert coincidencia_textual("soy alérgico a los cacahuetes", "Es alérgico a los cacahuetes")
    assert coincidencia_textual("me llamo Ana", "El Usuario se llama Ana")
    assert not coincidencia_textual("me gusta el cine", "Le gusta el café")


def test_deleted_memory_does_not_block_creating_it_again_later() -> None:
    existentes = [recuerdo("Le gusta el café", embedding=(1.0, 0.0))]
    olvidar = planificar_operacion(
        existentes, OperacionRecuerdo(accion="olvidar", contenido="Le gusta el café"), 0.8
    )
    sin_recuerdo = aplicar_plan(existentes, olvidar)
    assert sin_recuerdo == []

    crear = planificar_operacion(
        sin_recuerdo,
        OperacionRecuerdo(
            accion="guardar",
            contenido="Le gusta el café",
            embedding=(1.0, 0.0),
        ),
        0.8,
    )
    assert crear.accion == "crear"


def test_token_budget_selects_recent_items_until_budget_is_exhausted() -> None:
    contenidos = ["a" * 20, "b" * 12, "c" * 100]
    assert estimar_tokens("a" * 20) == 5
    assert seleccionar_por_presupuesto(contenidos, 8) == [0, 1]
    assert seleccionar_por_presupuesto(contenidos, 7) == [0]
    assert seleccionar_por_presupuesto(contenidos, 100) == [0, 1, 2]
    assert seleccionar_por_presupuesto(contenidos, 0) == []


def test_parse_extraction_accepts_flat_and_grouped_operation_formats() -> None:
    plano = parsear_operaciones(
        json.dumps(
            {
                "operaciones": [
                    {
                        "accion": "guardar",
                        "contenido": "Le gusta el café",
                        "critico": False,
                    },
                    {
                        "accion": "actualizar",
                        "id": str(ID_EXISTENTE),
                        "contenido": "Vive en Valencia",
                    },
                    {"accion": "olvidar", "id": str(ID_NUEVO)},
                ]
            }
        )
    )
    assert [(op.accion, op.contenido, op.id) for op in plano] == [
        ("guardar", "Le gusta el café", None),
        ("actualizar", "Vive en Valencia", ID_EXISTENTE),
        ("olvidar", None, ID_NUEVO),
    ]

    agrupado = parsear_operaciones(
        "```json\n"
        + json.dumps(
            {
                "altas": ["El Usuario se llama Ana"],
                "actualizaciones": [{"id": str(ID_EXISTENTE), "contenido": "Trabaja en Sevilla"}],
                "bajas": [{"contenido": "Le gusta el café"}],
            }
        )
        + "\n```"
    )
    assert [op.accion for op in agrupado] == ["guardar", "actualizar", "olvidar"]
    assert agrupado[0].contenido == "El Usuario se llama Ana"
    assert agrupado[2].contenido == "Le gusta el café"


def test_parse_extraction_rejects_empty_or_invalid_output() -> None:
    with pytest.raises(ValueError):
        parsear_operaciones("")
    with pytest.raises(ValueError):
        parsear_operaciones("no es json")
    with pytest.raises(ValueError):
        parsear_operaciones("[]")
