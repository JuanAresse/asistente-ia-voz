"""Validación offline del banco `interrupcion` v1 (VAD, Manos libres e Interrupción).

El banco referencia WAV etiquetados del frontend y se ejecuta con el arnés de
navegador (Playwright). Este módulo valida su esquema, la coherencia entre las
expectativas y el guion del **Proveedor falso**, y que los fixtures y sus
etiquetas existan y coincidan con los SHA-256 declarados. El manifiesto
SHA-256 del banco lo valida el validador común de ``evals.esquema``.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[2]

CATEGORIAS: tuple[str, ...] = (
    "manos_libres",
    "sin_voz",
    "voz_corta",
    "voz_en_ingles",
    "interrupcion_hablando",
    "interrupcion_pensando",
)
_MODOS: frozenset[str] = frozenset({"manos_libres"})
_TIPOS_ESPERADO: frozenset[str] = frozenset(
    {"manos_libres", "voz_en_ingles", "sin_voz", "voz_corta", "interrupcion"}
)
_TIPO_POR_CATEGORIA: dict[str, str] = {
    "manos_libres": "manos_libres",
    "sin_voz": "sin_voz",
    "voz_corta": "voz_corta",
    "voz_en_ingles": "voz_en_ingles",
    "interrupcion_hablando": "interrupcion",
    "interrupcion_pensando": "interrupcion",
}
_FASE_POR_CATEGORIA: dict[str, str] = {
    "interrupcion_hablando": "hablando",
    "interrupcion_pensando": "pensando",
}
_CLAVES_CHAT_REPLY: frozenset[str] = frozenset({"texto", "retraso", "piezas", "tool_calls"})
_CLAVES_GUION: frozenset[str] = frozenset(
    {
        "mode",
        "mode_por_ruta",
        "delay_seconds",
        "speech_delay_seconds",
        "speech_seconds",
        "transcriptions",
        "chat_replies",
        "responses_replies",
        "responses_mode",
        "responses_delay_seconds",
        "web_search_replies",
        "web_search_delay_seconds",
        "completion_replies",
        "extraction_replies",
        "extraction_mode",
        "embedding_replies",
        "embedding_map",
        "fail_embeddings",
        "usage",
        "transcription_usage",
        "proveedor",
    }
)
_PATRON_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_PATRON_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _es_entero_no_negativo(valor: object) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool) and valor >= 0


def _es_numero_no_negativo(valor: object) -> bool:
    return isinstance(valor, int | float) and not isinstance(valor, bool) and valor >= 0


def _texto_no_vacio(valor: object) -> bool:
    return isinstance(valor, str) and bool(valor.strip())


def _sha256_archivo(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def _cargar_json(ruta: Path) -> Any:
    return json.loads(ruta.read_text(encoding="utf-8"))


def _validar_intervalos_etiquetas(
    etiquetas: object, *, prefijo: str, errores: list[str]
) -> dict[str, Any] | None:
    if not isinstance(etiquetas, dict):
        errores.append(f"{prefijo}: las etiquetas deben ser un objeto JSON")
        return None
    formato = etiquetas.get("formato")
    intervalos = etiquetas.get("intervalos")
    if not isinstance(formato, dict) or not isinstance(formato.get("duracion_ms"), int):
        errores.append(f"{prefijo}: etiquetas sin formato.duracion_ms válido")
        return None
    duracion = formato["duracion_ms"]
    if not isinstance(intervalos, list) or not intervalos:
        errores.append(f"{prefijo}: etiquetas sin intervalos")
        return None
    cursor = 0
    for indice, intervalo in enumerate(intervalos):
        ubicacion = f"{prefijo}: intervalos[{indice}]"
        if not isinstance(intervalo, dict):
            errores.append(f"{ubicacion}: debe ser un objeto JSON")
            return None
        inicio = intervalo.get("inicio_ms")
        fin = intervalo.get("fin_ms")
        tipo = intervalo.get("tipo")
        if tipo not in {"voz", "silencio", "ruido"}:
            errores.append(f"{ubicacion}: tipo inválido {tipo!r}")
        if not (
            isinstance(inicio, int)
            and isinstance(fin, int)
            and not isinstance(inicio, bool)
            and not isinstance(fin, bool)
            and inicio >= 0
            and fin > inicio
        ):
            errores.append(f"{ubicacion}: inicio_ms/fin_ms inválidos")
            return None
        if inicio != cursor:
            errores.append(
                f"{ubicacion}: los intervalos deben ser contiguos sin huecos ni solapes "
                f"(se esperaba inicio_ms={cursor}, llegó {inicio})"
            )
        cursor = fin
    if cursor != duracion:
        errores.append(
            f"{prefijo}: los intervalos terminan en {cursor} ms y la duración es {duracion} ms"
        )
    tramos_voz = [
        {"inicio_ms": intervalo["inicio_ms"], "fin_ms": intervalo["fin_ms"]}
        for intervalo in intervalos
        if isinstance(intervalo, dict) and intervalo.get("tipo") == "voz"
    ]
    if etiquetas.get("tramos_voz") != tramos_voz:
        errores.append(f"{prefijo}: tramos_voz no coincide con los intervalos de tipo voz")
    return etiquetas


def _validar_fixtures(
    banco: Mapping[str, Any], *, prefijo: str, errores: list[str]
) -> dict[str, dict[str, Any]]:
    fixtures = banco.get("fixtures")
    if not isinstance(fixtures, dict) or not fixtures:
        errores.append(f"{prefijo}: 'fixtures' debe ser un objeto no vacío")
        return {}
    etiquetas_por_fixture: dict[str, dict[str, Any]] = {}
    for nombre, datos in fixtures.items():
        ubicacion = f"{prefijo}: fixtures['{nombre}']"
        if not isinstance(nombre, str) or not _PATRON_ID.fullmatch(nombre):
            errores.append(f"{ubicacion}: nombre de fixture inválido")
            continue
        if not isinstance(datos, dict):
            errores.append(f"{ubicacion}: debe ser un objeto JSON")
            continue
        rutas: dict[str, Path] = {}
        for campo in ("wav", "etiquetas"):
            valor = datos.get(campo)
            if not _texto_no_vacio(valor):
                errores.append(f"{ubicacion}: falta '{campo}'")
                continue
            ruta = (RAIZ / str(valor)).resolve()
            if not ruta.exists():
                errores.append(f"{ubicacion}: no existe el archivo {valor}")
                continue
            rutas[campo] = ruta
        for campo in ("wav_sha256", "etiquetas_sha256"):
            valor = datos.get(campo)
            if not isinstance(valor, str) or not _PATRON_SHA256.fullmatch(valor):
                errores.append(f"{ubicacion}: '{campo}' debe ser un SHA-256 hexadecimal")
                continue
            archivo = rutas.get(campo.removesuffix("_sha256"))
            if archivo is None:
                continue
            actual = _sha256_archivo(archivo)
            if valor != actual:
                errores.append(
                    f"{ubicacion}: {campo} no coincide con el archivo {archivo.name} "
                    f"(declarado {valor}, calculado {actual})"
                )
        if "etiquetas" not in rutas:
            continue
        try:
            etiquetas = _cargar_json(rutas["etiquetas"])
        except (OSError, json.JSONDecodeError) as exc:
            errores.append(f"{ubicacion}: etiquetas ilegibles ({exc})")
            continue
        etiquetas_validas = _validar_intervalos_etiquetas(
            etiquetas, prefijo=f"{ubicacion}.etiquetas", errores=errores
        )
        if etiquetas_validas is None:
            continue
        if etiquetas_validas.get("id") != nombre:
            errores.append(
                f"{ubicacion}: el id de las etiquetas ({etiquetas_validas.get('id')!r}) "
                f"no coincide con el fixture"
            )
        if "wav" in rutas and etiquetas_validas.get("wav_sha256") != _sha256_archivo(rutas["wav"]):
            errores.append(f"{ubicacion}: wav_sha256 de las etiquetas no coincide con el WAV")
        etiquetas_por_fixture[nombre] = etiquetas_validas
    return etiquetas_por_fixture


def _validar_guion(guion: object, *, prefijo: str, errores: list[str]) -> dict[str, Any] | None:
    if not isinstance(guion, dict) or not guion:
        errores.append(f"{prefijo}: falta guion_fake")
        return None
    desconocidas = sorted(set(guion) - _CLAVES_GUION)
    if desconocidas:
        errores.append(f"{prefijo}: guion_fake tiene claves desconocidas {desconocidas}")
    transcripciones = guion.get("transcriptions")
    if (
        not isinstance(transcripciones, list)
        or not transcripciones
        or not all(_texto_no_vacio(texto) for texto in transcripciones)
    ):
        errores.append(
            f"{prefijo}: guion_fake.transcriptions debe ser una lista no vacía de textos"
        )
    replies = guion.get("chat_replies")
    if not isinstance(replies, list) or not replies:
        errores.append(f"{prefijo}: guion_fake.chat_replies debe ser una lista no vacía")
    else:
        for indice, reply in enumerate(replies):
            ubicacion = f"{prefijo}: guion_fake.chat_replies[{indice}]"
            if not isinstance(reply, dict):
                errores.append(f"{ubicacion} debe ser un objeto JSON")
                continue
            no_permitidas = sorted(set(reply) - _CLAVES_CHAT_REPLY)
            if no_permitidas:
                errores.append(f"{ubicacion}: claves desconocidas {no_permitidas}")
            if "texto" in reply and not isinstance(reply["texto"], str):
                errores.append(f"{ubicacion}: 'texto' debe ser texto")
            if "retraso" in reply and not _es_numero_no_negativo(reply["retraso"]):
                errores.append(f"{ubicacion}: 'retraso' debe ser un número >= 0")
            if "piezas" in reply and not (
                isinstance(reply["piezas"], list)
                and reply["piezas"]
                and all(_texto_no_vacio(pieza) for pieza in reply["piezas"])
            ):
                errores.append(f"{ubicacion}: 'piezas' debe ser una lista no vacía de textos")
            if "tool_calls" in reply and not isinstance(reply["tool_calls"], list):
                errores.append(f"{ubicacion}: 'tool_calls' debe ser una lista")
    for campo in ("extraction_replies", "completion_replies", "embedding_replies"):
        if campo in guion and not isinstance(guion[campo], list):
            errores.append(f"{prefijo}: guion_fake.{campo} debe ser una lista")
    for campo in ("delay_seconds", "speech_delay_seconds", "speech_seconds"):
        if campo in guion and not _es_numero_no_negativo(guion[campo]):
            errores.append(f"{prefijo}: guion_fake.{campo} debe ser un número >= 0")
    return guion


def _texto_de_reply(reply: Mapping[str, Any]) -> str:
    piezas = reply.get("piezas")
    if isinstance(piezas, list):
        return "".join(str(pieza) for pieza in piezas)
    texto = reply.get("texto")
    return str(texto) if isinstance(texto, str) else ""


def _validar_esperado_comun(
    esperado: Mapping[str, Any], *, prefijo: str, errores: list[str]
) -> None:
    for campo in ("activaciones_vad", "envios"):
        if not _es_entero_no_negativo(esperado.get(campo)):
            errores.append(f"{prefijo}: esperado.{campo} debe ser un entero >= 0")
    if "envio_respeta_cierre" in esperado and not isinstance(
        esperado["envio_respeta_cierre"], bool
    ):
        errores.append(f"{prefijo}: esperado.envio_respeta_cierre debe ser booleano")


def _validar_manos_libres(
    caso: Mapping[str, Any],
    esperado: Mapping[str, Any],
    guion: Mapping[str, Any],
    *,
    prefijo: str,
    errores: list[str],
) -> None:
    if not _es_entero_no_negativo(esperado.get("turnos_completados_min")):
        errores.append(f"{prefijo}: esperado.turnos_completados_min debe ser un entero >= 0")
    maximo = esperado.get("turnos_completados_max")
    minimo = esperado.get("turnos_completados_min")
    if maximo is not None:
        if not _es_entero_no_negativo(maximo):
            errores.append(f"{prefijo}: esperado.turnos_completados_max debe ser un entero >= 0")
        elif isinstance(minimo, int) and maximo < minimo:
            errores.append(
                f"{prefijo}: esperado.turnos_completados_max no puede ser menor que el mínimo"
            )
    activaciones_vad = esperado.get("activaciones_vad")
    if (
        not isinstance(activaciones_vad, int)
        or isinstance(activaciones_vad, bool)
        or activaciones_vad < 1
    ):
        errores.append(f"{prefijo}: un escenario de voz válida debe esperar activaciones_vad >= 1")
    envios = esperado.get("envios")
    if not isinstance(envios, int) or isinstance(envios, bool) or envios < 1:
        errores.append(f"{prefijo}: un escenario de voz válida debe esperar envios >= 1")
    ultimo = esperado.get("ultimo_turno")
    if not isinstance(ultimo, dict):
        errores.append(f"{prefijo}: esperado.ultimo_turno debe ser un objeto")
        return
    texto_usuario = ultimo.get("texto_usuario")
    texto_asistente = ultimo.get("texto_asistente")
    if not _texto_no_vacio(texto_usuario):
        errores.append(f"{prefijo}: esperado.ultimo_turno.texto_usuario debe ser texto no vacío")
    if not _texto_no_vacio(texto_asistente):
        errores.append(f"{prefijo}: esperado.ultimo_turno.texto_asistente debe ser texto no vacío")
    transcripciones = guion.get("transcriptions")
    replies = guion.get("chat_replies")
    if isinstance(transcripciones, list) and texto_usuario not in transcripciones:
        errores.append(
            f"{prefijo}: esperado.ultimo_turno.texto_usuario no está en guion_fake.transcriptions"
        )
    if (
        isinstance(transcripciones, list)
        and isinstance(esperado.get("envios"), int)
        and len(transcripciones) < max(1, esperado["envios"])
    ):
        errores.append(f"{prefijo}: guion_fake.transcriptions no alcanza para los envíos esperados")
    if isinstance(replies, list):
        textos = [_texto_de_reply(r) for r in replies if isinstance(r, Mapping)]
        if texto_asistente not in textos:
            errores.append(
                f"{prefijo}: esperado.ultimo_turno.texto_asistente no está en "
                "guion_fake.chat_replies"
            )
    if caso.get("categoria") == "voz_en_ingles" and caso.get("idioma") != "en":
        errores.append(f"{prefijo}: los escenarios voz_en_ingles deben declarar idioma 'en'")


def _validar_sin_voz(
    esperado: Mapping[str, Any],
    etiquetas: Mapping[str, Any] | None,
    *,
    prefijo: str,
    errores: list[str],
) -> None:
    if esperado.get("activaciones_vad") != 0:
        errores.append(f"{prefijo}: un escenario sin voz debe esperar activaciones_vad = 0")
    if esperado.get("envios") != 0:
        errores.append(f"{prefijo}: un escenario sin voz debe esperar envios = 0")
    minimo = esperado.get("turnos_completados_min")
    if minimo is not None and minimo != 0:
        errores.append(f"{prefijo}: un escenario sin voz debe esperar 0 Turnos completados")
    if etiquetas is not None and etiquetas.get("tramos_voz"):
        errores.append(
            f"{prefijo}: el fixture de un escenario sin voz no puede tener tramos_voz etiquetados"
        )


def _validar_voz_corta(
    esperado: Mapping[str, Any],
    etiquetas: Mapping[str, Any] | None,
    *,
    prefijo: str,
    errores: list[str],
) -> None:
    if esperado.get("activaciones_vad") != 0:
        errores.append(f"{prefijo}: voz_corta debe esperar activaciones_vad = 0")
    if esperado.get("envios") != 0:
        errores.append(f"{prefijo}: voz_corta debe esperar envios = 0")
    if esperado.get("fn_documentado") is not True:
        errores.append(f"{prefijo}: voz_corta debe declarar esperado.fn_documentado = true")
    if etiquetas is not None:
        tramos = etiquetas.get("tramos_voz")
        if not isinstance(tramos, list) or not tramos:
            errores.append(f"{prefijo}: el fixture de voz_corta debe tener un tramo de voz")
        else:
            duraciones = [t["fin_ms"] - t["inicio_ms"] for t in tramos if isinstance(t, Mapping)]
            if not duraciones or max(duraciones) >= 250:
                errores.append(
                    f"{prefijo}: voz_corta debe tener voz etiquetada de menos de 250 ms "
                    "(habla mínima del VAD)"
                )


def _validar_interrupcion(
    caso: Mapping[str, Any],
    esperado: Mapping[str, Any],
    guion: Mapping[str, Any],
    etiquetas: Mapping[str, Any] | None,
    *,
    prefijo: str,
    errores: list[str],
) -> None:
    categoria = caso.get("categoria")
    fase_esperada = _FASE_POR_CATEGORIA.get(str(categoria))
    if esperado.get("fase_interrupcion") != fase_esperada:
        errores.append(
            f"{prefijo}: esperado.fase_interrupcion debe ser {fase_esperada!r} "
            f"para la categoría {categoria!r}"
        )
    if esperado.get("activaciones_vad") != 2:
        errores.append(f"{prefijo}: una Interrupción debe esperar 2 activaciones del VAD")
    if esperado.get("envios") != 2:
        errores.append(f"{prefijo}: una Interrupción debe esperar 2 envíos (Turno inicial y nuevo)")
    audio_iniciado = esperado.get("audio_iniciado")
    if not isinstance(audio_iniciado, bool):
        errores.append(f"{prefijo}: esperado.audio_iniciado debe ser booleano")
    else:
        audio_detenido = esperado.get("audio_detenido")
        if audio_iniciado and audio_detenido is not True:
            errores.append(
                f"{prefijo}: si audio_iniciado es true, esperado.audio_detenido debe ser true"
            )
        if not audio_iniciado and audio_detenido is True:
            errores.append(
                f"{prefijo}: si audio_iniciado es false, audio_detenido no puede ser true"
            )
        if fase_esperada == "hablando" and not audio_iniciado:
            errores.append(f"{prefijo}: interrupcion_hablando debe tener audio_iniciado = true")
        if fase_esperada == "pensando" and audio_iniciado:
            errores.append(f"{prefijo}: interrupcion_pensando debe tener audio_iniciado = false")
    if esperado.get("persistido_interrumpido") is not True:
        errores.append(f"{prefijo}: una Interrupción debe esperar persistido_interrumpido = true")
    transcripciones = guion.get("transcriptions")
    replies = guion.get("chat_replies")
    if not isinstance(transcripciones, list) or len(transcripciones) < 2:
        errores.append(
            f"{prefijo}: guion_fake.transcriptions debe tener al menos 2 textos "
            "para la Interrupción"
        )
        transcripciones = []
    if isinstance(replies, list) and len(replies) < 2:
        errores.append(
            f"{prefijo}: guion_fake.chat_replies debe tener al menos 2 respuestas "
            "para la Interrupción"
        )
    turno = esperado.get("turno_interrumpido")
    if not isinstance(turno, dict):
        errores.append(f"{prefijo}: esperado.turno_interrumpido debe ser un objeto")
    else:
        if not _texto_no_vacio(turno.get("texto_usuario")):
            errores.append(
                f"{prefijo}: esperado.turno_interrumpido.texto_usuario debe ser texto no vacío"
            )
        elif transcripciones and turno["texto_usuario"] != transcripciones[0]:
            errores.append(
                f"{prefijo}: turno_interrumpido.texto_usuario debe coincidir con "
                "guion_fake.transcriptions[0]"
            )
        if not isinstance(turno.get("texto_alcanzado_no_vacio"), bool):
            errores.append(
                f"{prefijo}: esperado.turno_interrumpido.texto_alcanzado_no_vacio debe ser booleano"
            )
        contiene = turno.get("texto_asistente_contiene")
        if contiene is not None and not _texto_no_vacio(contiene):
            errores.append(
                f"{prefijo}: esperado.turno_interrumpido.texto_asistente_contiene debe ser texto"
            )
        if isinstance(replies, list) and replies and isinstance(replies[0], Mapping):
            texto_primera = _texto_de_reply(replies[0])
            if isinstance(contiene, str) and contiene not in texto_primera:
                errores.append(
                    f"{prefijo}: turno_interrumpido.texto_asistente_contiene no está en "
                    "guion_fake.chat_replies[0]"
                )
        if fase_esperada == "hablando" and not _texto_no_vacio(contiene):
            errores.append(
                f"{prefijo}: interrupcion_hablando debe indicar "
                "turno_interrumpido.texto_asistente_contiene"
            )
        if fase_esperada == "hablando" and turno.get("texto_alcanzado_no_vacio") is not True:
            errores.append(
                f"{prefijo}: interrupcion_hablando debe esperar texto_alcanzado_no_vacio = true"
            )
    contexto = esperado.get("contexto_siguiente")
    if not isinstance(contexto, dict):
        errores.append(f"{prefijo}: esperado.contexto_siguiente debe ser un objeto")
    else:
        usuario_siguiente = contexto.get("texto_usuario")
        asistente_siguiente = contexto.get("texto_asistente")
        if not _texto_no_vacio(usuario_siguiente):
            errores.append(
                f"{prefijo}: esperado.contexto_siguiente.texto_usuario debe ser texto no vacío"
            )
        elif len(transcripciones) >= 2 and usuario_siguiente != transcripciones[1]:
            errores.append(
                f"{prefijo}: contexto_siguiente.texto_usuario debe coincidir con "
                "guion_fake.transcriptions[1]"
            )
        if not _texto_no_vacio(asistente_siguiente):
            errores.append(
                f"{prefijo}: esperado.contexto_siguiente.texto_asistente debe ser texto no vacío"
            )
        elif isinstance(replies, list):
            textos = [_texto_de_reply(r) for r in replies if isinstance(r, Mapping)]
            if textos and asistente_siguiente != textos[-1]:
                errores.append(
                    f"{prefijo}: contexto_siguiente.texto_asistente debe coincidir con "
                    "la última respuesta de guion_fake.chat_replies"
                )
        previos = contexto.get("mensajes_previos_contienen")
        if not (
            isinstance(previos, list)
            and previos
            and all(_texto_no_vacio(fragmento) for fragmento in previos)
        ):
            errores.append(
                f"{prefijo}: esperado.contexto_siguiente.mensajes_previos_contienen debe ser "
                "una lista no vacía de textos"
            )
        elif (
            isinstance(turno, dict)
            and _texto_no_vacio(turno.get("texto_usuario"))
            and turno["texto_usuario"] not in previos
        ):
            errores.append(
                f"{prefijo}: mensajes_previos_contienen debe incluir el texto del Usuario "
                "del Turno interrumpido"
            )
        if (
            isinstance(previos, list)
            and isinstance(turno, dict)
            and _texto_no_vacio(turno.get("texto_asistente_contiene"))
            and turno["texto_asistente_contiene"] not in previos
        ):
            errores.append(
                f"{prefijo}: mensajes_previos_contienen debe incluir el fragmento de texto "
                "alcanzado del Turno interrumpido"
            )
    if etiquetas is not None:
        tramos = etiquetas.get("tramos_voz")
        if not isinstance(tramos, list) or len(tramos) < 2:
            errores.append(
                f"{prefijo}: una Interrupción necesita un fixture con al menos 2 tramos de voz"
            )


def validar_banco_interrupcion(datos: Any, *, nombre: str = "banco") -> list[str]:
    """Valida el banco ``interrupcion`` y devuelve errores legibles (vacío si OK)."""
    errores: list[str] = []
    if not isinstance(datos, dict):
        return [f"{nombre}: el banco debe ser un objeto JSON"]
    casos = datos.get("casos")
    if not isinstance(casos, list):
        casos = []
    n = datos.get("n")
    if not _es_entero_no_negativo(n) or n != len(casos):
        errores.append(
            f"{nombre}: 'n' debe ser un entero >= 1 igual a la cantidad de casos ({len(casos)})"
        )
    etiquetas_por_fixture = _validar_fixtures(datos, prefijo=nombre, errores=errores)
    ids_vistos: set[str] = set()
    for indice, caso in enumerate(casos):
        if not isinstance(caso, dict):
            continue
        id_caso = caso.get("id")
        prefijo = (
            f"{nombre}: caso '{id_caso}'"
            if isinstance(id_caso, str) and id_caso
            else f"{nombre}: casos[{indice}]"
        )
        if isinstance(id_caso, str):
            if id_caso in ids_vistos:
                errores.append(f"{nombre}: id de caso duplicado: '{id_caso}'")
            ids_vistos.add(id_caso)
        categoria = caso.get("categoria")
        if categoria not in CATEGORIAS:
            errores.append(
                f"{prefijo}: 'categoria' debe ser una de {list(CATEGORIAS)} (llegó {categoria!r})"
            )
        if caso.get("modo") not in _MODOS:
            errores.append(f"{prefijo}: 'modo' debe ser uno de {sorted(_MODOS)}")
        fixture = caso.get("fixture")
        etiquetas = etiquetas_por_fixture.get(fixture) if isinstance(fixture, str) else None
        if not isinstance(fixture, str) or fixture not in (datos.get("fixtures") or {}):
            errores.append(
                f"{prefijo}: 'fixture' {fixture!r} debe referenciar una clave de 'fixtures'"
            )
        silencio = caso.get("silencio_cierre_ms")
        if (
            not isinstance(silencio, int)
            or isinstance(silencio, bool)
            or not 500 <= silencio <= 2000
        ):
            errores.append(f"{prefijo}: 'silencio_cierre_ms' debe ser un entero entre 500 y 2000")
        guion = _validar_guion(caso.get("guion_fake"), prefijo=prefijo, errores=errores)
        esperado = caso.get("esperado")
        if not isinstance(esperado, dict) or not esperado:
            errores.append(f"{prefijo}: esperado no puede estar vacío")
            continue
        tipo = esperado.get("tipo")
        if tipo not in _TIPOS_ESPERADO:
            errores.append(f"{prefijo}: esperado.tipo debe ser uno de {sorted(_TIPOS_ESPERADO)}")
        elif isinstance(categoria, str) and _TIPO_POR_CATEGORIA.get(categoria) != tipo:
            errores.append(
                f"{prefijo}: esperado.tipo {tipo!r} no corresponde a la categoría {categoria!r}"
            )
        _validar_esperado_comun(esperado, prefijo=prefijo, errores=errores)
        if tipo in {"manos_libres", "voz_en_ingles"}:
            if guion is not None:
                _validar_manos_libres(caso, esperado, guion, prefijo=prefijo, errores=errores)
        elif tipo == "sin_voz":
            _validar_sin_voz(esperado, etiquetas, prefijo=prefijo, errores=errores)
        elif tipo == "voz_corta":
            _validar_voz_corta(esperado, etiquetas, prefijo=prefijo, errores=errores)
        elif tipo == "interrupcion" and guion is not None:
            _validar_interrupcion(
                caso, esperado, guion, etiquetas, prefijo=prefijo, errores=errores
            )
    return errores
