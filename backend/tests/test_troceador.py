from datetime import UTC, datetime

from app.services.turnos import TroceadorFrases, construir_system_prompt


def test_splits_complete_sentences_and_keeps_the_remainder() -> None:
    troceador = TroceadorFrases()

    assert troceador.agregar("Hola") == []
    assert troceador.agregar(" mundo. ¿Qué") == ["Hola mundo."]
    assert troceador.vaciar() == "¿Qué"
    assert troceador.vaciar() is None


def test_emits_sentence_when_terminator_closes_the_chunk() -> None:
    troceador = TroceadorFrases()

    assert troceador.agregar("Primera frase. ") == ["Primera frase."]
    assert troceador.agregar("Segunda frase") == []
    assert troceador.agregar(".") == ["Segunda frase."]


def test_does_not_split_decimals() -> None:
    troceador = TroceadorFrases()

    assert troceador.agregar("El valor es 3.14 y sigue") == []
    assert troceador.vaciar() == "El valor es 3.14 y sigue"


def test_splits_long_text_without_punctuation_at_a_word_boundary() -> None:
    troceador = TroceadorFrases(max_longitud=20)

    frases = troceador.agregar("uno dos tres cuatro cinco seis siete")

    assert frases == ["uno dos tres cuatro"]
    assert troceador.vaciar() == "cinco seis siete"


def test_system_prompt_mentions_language_timezone_and_local_time() -> None:
    ahora = datetime(2026, 12, 20, 10, 30, tzinfo=UTC)

    es = construir_system_prompt(idioma="es", zona_horaria="Europe/Madrid", ahora=ahora)
    en = construir_system_prompt(idioma="en", zona_horaria="America/Bogota", ahora=ahora)

    assert "español" in es
    assert "2026-12-20 11:30" in es
    assert "Europe/Madrid" in es
    assert "English" in en
    assert "2026-12-20 05:30" in en
    assert "America/Bogota" in en


def test_system_prompt_falls_back_to_utc_for_unknown_timezone() -> None:
    ahora = datetime(2026, 12, 20, 10, 30, tzinfo=UTC)

    prompt = construir_system_prompt(idioma="es", zona_horaria="Marte/Olimpo", ahora=ahora)

    assert "2026-12-20 10:30" in prompt
