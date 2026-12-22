"""Esquema de bancos de evals v1, validador offline y manifiesto SHA-256.

Un banco es un JSON versionado con ``schema_version``, ``banco``, ``version``,
``descripcion``, ``casos`` y ``manifiesto``. El manifiesto se calcula sobre el JSON
canónico del banco sin el propio campo ``manifiesto`` (claves ordenadas, sin espacios y
UTF-8) con SHA-256 e incluye ``n_casos`` y las ``categorias`` ordenadas.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
MANIFIESTO_ALGORITMO = "sha256"
BANCOS_DIR = Path(__file__).resolve().parent / "bancos"

# Nombres de las Herramientas tal como los expone `app.tools.crear_registro`.
HERRAMIENTAS_REGISTRO: tuple[str, ...] = (
    "hora_fecha",
    "clima",
    "abrir_web",
    "recuerdo",
    "notas",
    "listas",
    "temporizador",
    "recordatorio",
    "buscar_web",
)
ESTADOS_TURNO: tuple[str, ...] = ("completado", "interrumpido", "fallido")
IDIOMAS: tuple[str, ...] = ("es", "en")
_PATRON_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_CLAVES_CHAT_REPLY = frozenset({"texto", "retraso", "piezas", "tool_calls"})
_CLAVES_PROVEEDOR_GUION = frozenset(
    {"usar_busqueda_web_nativa", "modelos", "voces", "capacidades_declaradas"}
)
_CLAVES_GUION_CONOCIDAS = frozenset(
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


def cargar_banco(ruta: Path) -> dict[str, Any]:
    """Carga un banco JSON; lanza ``ValueError`` con un mensaje legible si no es válido."""
    try:
        texto = ruta.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"{ruta}: no se pudo leer el banco ({exc})") from exc
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{ruta.name}: JSON no válido ({exc})") from exc
    if not isinstance(datos, dict):
        raise ValueError(f"{ruta.name}: el banco debe ser un objeto JSON")
    return datos


def resolver_ruta_banco(valor: str, *, bancos_dir: Path = BANCOS_DIR) -> Path:
    """Acepta el nombre del banco (``tool_calling``) o una ruta a un JSON."""
    if valor.endswith(".json") or "/" in valor or "\\" in valor:
        return Path(valor)
    return bancos_dir / f"{valor}.json"


def contenido_canonico(banco: Mapping[str, Any]) -> bytes:
    """JSON canónico (claves ordenadas, sin espacios) del banco sin su manifiesto."""
    sin_manifiesto = {clave: valor for clave, valor in banco.items() if clave != "manifiesto"}
    return json.dumps(
        sin_manifiesto, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")


def sha256_banco(banco: Mapping[str, Any]) -> str:
    """SHA-256 (hex) del contenido canónico del banco sin manifiesto."""
    return hashlib.sha256(contenido_canonico(banco)).hexdigest()


def _categorias_de(banco: Mapping[str, Any]) -> list[str]:
    casos = banco.get("casos")
    if not isinstance(casos, list):
        return []
    categorias: set[str] = set()
    for caso in casos:
        if isinstance(caso, dict):
            categoria = caso.get("categoria")
            if isinstance(categoria, str) and categoria.strip():
                categorias.add(categoria)
    return sorted(categorias)


def manifiesto_de(banco: Mapping[str, Any]) -> dict[str, Any]:
    """Manifiesto calculado: algoritmo, sha256, n_casos y categorías ordenadas."""
    casos = banco.get("casos")
    return {
        "algoritmo": MANIFIESTO_ALGORITMO,
        "sha256": sha256_banco(banco),
        "n_casos": len(casos) if isinstance(casos, list) else 0,
        "categorias": _categorias_de(banco),
    }


def recalcular_manifiesto(ruta: Path) -> dict[str, Any]:
    """Recalcula y escribe el manifiesto embebido del banco; devuelve el manifiesto."""
    banco = cargar_banco(ruta)
    manifiesto = manifiesto_de(banco)
    salida = {clave: valor for clave, valor in banco.items() if clave != "manifiesto"}
    salida["manifiesto"] = manifiesto
    with ruta.open("w", encoding="utf-8", newline="\n") as archivo:
        archivo.write(json.dumps(salida, ensure_ascii=False, indent=2) + "\n")
    return manifiesto


def _es_entero_positivo(valor: object) -> bool:
    return isinstance(valor, int) and not isinstance(valor, bool) and valor >= 1


def _es_numero_no_negativo(valor: object) -> bool:
    return isinstance(valor, int | float) and not isinstance(valor, bool) and valor >= 0


def _lista_de_textos(valor: object) -> bool:
    return isinstance(valor, list) and all(
        isinstance(elemento, str) and bool(elemento.strip()) for elemento in valor
    )


def _validar_texto_contiene(valor: object, *, campo: str, errores: list[str]) -> None:
    if isinstance(valor, str):
        if not valor.strip():
            errores.append(f"{campo} no puede estar vacío")
        return
    if not _lista_de_textos(valor):
        errores.append(f"{campo} debe ser texto no vacío o una lista de textos no vacíos")


def _validar_tool_call(
    llamada: object, *, ubicacion: str, errores: list[str]
) -> tuple[str, dict[str, Any]] | None:
    if not isinstance(llamada, dict):
        errores.append(f"{ubicacion}: cada tool_call debe ser un objeto JSON")
        return None
    nombre = llamada.get("name")
    if not isinstance(nombre, str) or not nombre.strip():
        errores.append(f"{ubicacion}: tool_call sin 'name' válido")
        return None
    if "id" in llamada and (not isinstance(llamada["id"], str) or not llamada["id"].strip()):
        errores.append(f"{ubicacion}: 'id' de tool_call debe ser texto no vacío")
    argumentos_brutos = llamada.get("arguments", {})
    if isinstance(argumentos_brutos, str):
        if not argumentos_brutos.strip():
            argumentos: Any = {}
        else:
            try:
                argumentos = json.loads(argumentos_brutos)
            except json.JSONDecodeError:
                errores.append(f"{ubicacion}: 'arguments' no es JSON válido")
                return None
    else:
        argumentos = argumentos_brutos
    if not isinstance(argumentos, dict):
        errores.append(f"{ubicacion}: 'arguments' debe ser un objeto JSON o texto JSON")
        return None
    return nombre, argumentos


def _validar_chat_replies(
    guion: dict[str, Any], *, prefijo: str, errores: list[str]
) -> list[tuple[str, dict[str, Any]]]:
    """Valida `chat_replies` y devuelve las llamadas a Herramientas en orden."""
    replies = guion.get("chat_replies")
    if not isinstance(replies, list) or not replies:
        errores.append(
            f"{prefijo}: guion_fake.chat_replies debe ser una lista no vacía en modo fake"
        )
        return []
    llamadas: list[tuple[str, dict[str, Any]]] = []
    for indice, reply in enumerate(replies):
        ubicacion = f"{prefijo}: guion_fake.chat_replies[{indice}]"
        if not isinstance(reply, dict):
            errores.append(f"{ubicacion} debe ser un objeto JSON")
            continue
        desconocidas = sorted(set(reply) - _CLAVES_CHAT_REPLY)
        if desconocidas:
            errores.append(f"{ubicacion}: claves desconocidas {desconocidas}")
        if "texto" in reply and not isinstance(reply["texto"], str):
            errores.append(f"{ubicacion}: 'texto' debe ser texto")
        if "retraso" in reply and not _es_numero_no_negativo(reply["retraso"]):
            errores.append(f"{ubicacion}: 'retraso' debe ser un número >= 0")
        if "piezas" in reply and not _lista_de_textos(reply["piezas"]):
            errores.append(f"{ubicacion}: 'piezas' debe ser una lista de textos no vacíos")
        tool_calls = reply.get("tool_calls", [])
        if not isinstance(tool_calls, list):
            errores.append(f"{ubicacion}: 'tool_calls' debe ser una lista")
            continue
        for indice_llamada, llamada in enumerate(tool_calls):
            resultado = _validar_tool_call(
                llamada,
                ubicacion=f"{ubicacion}.tool_calls[{indice_llamada}]",
                errores=errores,
            )
            if resultado is not None:
                llamadas.append(resultado)
    return llamadas


def _validar_guion_generico(guion: dict[str, Any], *, prefijo: str, errores: list[str]) -> None:
    desconocidas = sorted(set(guion) - _CLAVES_GUION_CONOCIDAS)
    if desconocidas:
        errores.append(f"{prefijo}: guion_fake tiene claves desconocidas {desconocidas}")
    if "mode" in guion and not isinstance(guion["mode"], str):
        errores.append(f"{prefijo}: guion_fake.mode debe ser texto")
    if "mode_por_ruta" in guion and not isinstance(guion["mode_por_ruta"], dict):
        errores.append(f"{prefijo}: guion_fake.mode_por_ruta debe ser un objeto")
    for campo in ("delay_seconds", "speech_delay_seconds", "speech_seconds"):
        if campo in guion and not _es_numero_no_negativo(guion[campo]):
            errores.append(f"{prefijo}: guion_fake.{campo} debe ser un número >= 0")
    if "transcriptions" in guion:
        transcripciones = guion["transcriptions"]
        if not isinstance(transcripciones, list):
            errores.append(f"{prefijo}: guion_fake.transcriptions debe ser una lista")
        elif not all(isinstance(texto, str) for texto in transcripciones):
            errores.append(f"{prefijo}: guion_fake.transcriptions debe contener textos")
    for campo in ("completion_replies", "extraction_replies", "embedding_replies"):
        if campo in guion and not isinstance(guion[campo], list):
            errores.append(f"{prefijo}: guion_fake.{campo} debe ser una lista")
    for campo in ("responses_replies", "web_search_replies"):
        if campo in guion and not isinstance(guion[campo], list):
            errores.append(f"{prefijo}: guion_fake.{campo} debe ser una lista")
    if "embedding_map" in guion and not isinstance(guion["embedding_map"], dict):
        errores.append(f"{prefijo}: guion_fake.embedding_map debe ser un objeto")
    if "fail_embeddings" in guion and not isinstance(guion["fail_embeddings"], bool):
        errores.append(f"{prefijo}: guion_fake.fail_embeddings debe ser booleano")
    if "usage" in guion and guion["usage"] is not None and not isinstance(guion["usage"], dict):
        errores.append(f"{prefijo}: guion_fake.usage debe ser un objeto o null")
    if (
        "transcription_usage" in guion
        and guion["transcription_usage"] is not None
        and not isinstance(guion["transcription_usage"], dict)
    ):
        errores.append(f"{prefijo}: guion_fake.transcription_usage debe ser un objeto o null")
    if "proveedor" in guion:
        proveedor = guion["proveedor"]
        if not isinstance(proveedor, dict):
            errores.append(f"{prefijo}: guion_fake.proveedor debe ser un objeto")
        else:
            no_permitidas = sorted(set(proveedor) - _CLAVES_PROVEEDOR_GUION)
            if no_permitidas:
                errores.append(
                    f"{prefijo}: guion_fake.proveedor tiene claves no permitidas {no_permitidas}"
                )
            if "usar_busqueda_web_nativa" in proveedor and not isinstance(
                proveedor["usar_busqueda_web_nativa"], bool
            ):
                errores.append(
                    f"{prefijo}: guion_fake.proveedor.usar_busqueda_web_nativa debe ser booleano"
                )
            if "capacidades_declaradas" in proveedor:
                capacidades = proveedor["capacidades_declaradas"]
                if not isinstance(capacidades, dict):
                    errores.append(
                        f"{prefijo}: guion_fake.proveedor.capacidades_declaradas debe ser un objeto"
                    )
                else:
                    no_permitidas = sorted(set(capacidades) - {"stt", "tts", "embeddings"})
                    if no_permitidas:
                        errores.append(
                            f"{prefijo}: guion_fake.proveedor.capacidades_declaradas tiene "
                            f"claves no permitidas {no_permitidas}"
                        )
                    for nombre_capacidad in ("stt", "tts", "embeddings"):
                        if nombre_capacidad in capacidades and not isinstance(
                            capacidades[nombre_capacidad], bool
                        ):
                            errores.append(
                                f"{prefijo}: guion_fake.proveedor.capacidades_declaradas."
                                f"{nombre_capacidad} debe ser booleano"
                            )


def _validar_esperado_tool_calling(
    esperado: dict[str, Any], *, prefijo: str, errores: list[str]
) -> list[dict[str, Any]]:
    herramientas = esperado.get("herramientas")
    if not isinstance(herramientas, list):
        errores.append(f"{prefijo}: esperado.herramientas debe ser una lista")
        herramientas_validas: list[dict[str, Any]] = []
    else:
        herramientas_validas = [h for h in herramientas if isinstance(h, dict)]
        if len(herramientas_validas) != len(herramientas):
            errores.append(f"{prefijo}: cada entrada de esperado.herramientas debe ser un objeto")
    for indice, herramienta in enumerate(herramientas_validas):
        ubicacion = f"{prefijo}: esperado.herramientas[{indice}]"
        nombre = herramienta.get("nombre")
        if not isinstance(nombre, str) or not nombre.strip():
            errores.append(f"{ubicacion}: falta 'nombre'")
        elif nombre not in HERRAMIENTAS_REGISTRO:
            errores.append(f"{ubicacion}: herramienta esperada '{nombre}' no existe en el registro")
        if "argumentos" in herramienta and not isinstance(herramienta["argumentos"], dict):
            errores.append(f"{ubicacion}: 'argumentos' debe ser un objeto JSON")
        if "resultado" in herramienta:
            resultado = herramienta["resultado"]
            if not isinstance(resultado, dict) or not isinstance(resultado.get("ok"), bool):
                errores.append(f"{ubicacion}: 'resultado' debe ser un objeto con 'ok' booleano")
            elif resultado["ok"] is False:
                codigo = resultado.get("error")
                if not isinstance(codigo, str) or not codigo.strip():
                    errores.append(
                        f"{ubicacion}: 'resultado' con ok=false debe indicar 'error' (código)"
                    )
            elif "error" in resultado:
                errores.append(f"{ubicacion}: 'resultado' con ok=true no debe indicar 'error'")

    sin_herramientas = esperado.get("sin_herramientas")
    if not isinstance(sin_herramientas, bool):
        errores.append(f"{prefijo}: esperado.sin_herramientas debe ser booleano")
    elif isinstance(herramientas, list) and sin_herramientas != (len(herramientas) == 0):
        errores.append(
            f"{prefijo}: esperado.sin_herramientas debe ser true si y solo si "
            "esperado.herramientas está vacía"
        )

    estado = esperado.get("estado_turno")
    if estado not in ESTADOS_TURNO:
        errores.append(f"{prefijo}: esperado.estado_turno debe ser uno de {list(ESTADOS_TURNO)}")
    if "pasos_max" not in esperado or not _es_entero_positivo(esperado.get("pasos_max")):
        errores.append(f"{prefijo}: esperado.pasos_max debe ser un entero >= 1")
    if "pasos_min" in esperado and (
        not isinstance(esperado["pasos_min"], int)
        or isinstance(esperado["pasos_min"], bool)
        or esperado["pasos_min"] < 0
    ):
        errores.append(f"{prefijo}: esperado.pasos_min debe ser un entero >= 0")
    if "codigo_error_turno" in esperado and (
        not isinstance(esperado["codigo_error_turno"], str)
        or not esperado["codigo_error_turno"].strip()
    ):
        errores.append(f"{prefijo}: esperado.codigo_error_turno debe ser texto no vacío")
    if "texto_no_vacio" in esperado and not isinstance(esperado["texto_no_vacio"], bool):
        errores.append(f"{prefijo}: esperado.texto_no_vacio debe ser booleano")
    if "texto_contiene" in esperado:
        _validar_texto_contiene(
            esperado["texto_contiene"],
            campo=f"{prefijo}: esperado.texto_contiene",
            errores=errores,
        )
    if "efectos" in esperado:
        efectos = esperado["efectos"]
        if not isinstance(efectos, list):
            errores.append(f"{prefijo}: esperado.efectos debe ser una lista")
        else:
            for indice, efecto in enumerate(efectos):
                _validar_efecto(
                    efecto, ubicacion=f"{prefijo}: esperado.efectos[{indice}]", errores=errores
                )
    return herramientas_validas


def _validar_iguales(iguales: object, *, ubicacion: str, errores: list[str]) -> None:
    if not isinstance(iguales, dict) or not all(
        isinstance(clave, str) and clave.strip() for clave in iguales
    ):
        errores.append(f"{ubicacion}: 'iguales' debe ser un objeto con claves de texto")


def _validar_efecto(efecto: object, *, ubicacion: str, errores: list[str]) -> None:
    if not isinstance(efecto, dict):
        errores.append(f"{ubicacion}: cada efecto debe ser un objeto JSON")
        return
    tipo = efecto.get("tipo")
    if tipo == "evento":
        evento = efecto.get("evento")
        if not isinstance(evento, str) or not evento.strip():
            errores.append(f"{ubicacion}: efecto evento sin 'evento' válido")
        _validar_iguales(efecto.get("iguales", {}), ubicacion=ubicacion, errores=errores)
        if "contiene" in efecto:
            _validar_texto_contiene(
                efecto["contiene"], campo=f"{ubicacion}: 'contiene'", errores=errores
            )
    elif tipo == "api":
        ruta = efecto.get("ruta")
        if not isinstance(ruta, str) or not ruta.startswith("/"):
            errores.append(f"{ubicacion}: efecto api sin 'ruta' que empiece por '/'")
        metodo = efecto.get("metodo", "GET")
        if metodo not in {"GET", "POST", "PATCH", "DELETE"}:
            errores.append(f"{ubicacion}: método de efecto api no permitido '{metodo}'")
        if "contiene" in efecto:
            _validar_texto_contiene(
                efecto["contiene"], campo=f"{ubicacion}: 'contiene'", errores=errores
            )
        if "no_contiene" in efecto:
            _validar_texto_contiene(
                efecto["no_contiene"], campo=f"{ubicacion}: 'no_contiene'", errores=errores
            )
        status = efecto.get("status", 200)
        if not isinstance(status, int) or isinstance(status, bool):
            errores.append(f"{ubicacion}: 'status' debe ser un entero")
    elif tipo in {"herramientas_ofrecidas_no_incluye", "herramientas_ofrecidas_incluye"}:
        valor = efecto.get("herramientas")
        if isinstance(valor, str):
            nombres = [valor.strip()] if valor.strip() else []
        elif (
            isinstance(valor, list)
            and valor
            and all(isinstance(elemento, str) and elemento.strip() for elemento in valor)
        ):
            nombres = [elemento.strip() for elemento in valor]
        else:
            nombres = []
        if not nombres:
            errores.append(f"{ubicacion}: '{tipo}' necesita 'herramientas' con uno o más nombres")
        for nombre in nombres:
            if nombre not in HERRAMIENTAS_REGISTRO:
                errores.append(f"{ubicacion}: herramienta '{nombre}' no existe en el registro")
    elif tipo == "log":
        evento = efecto.get("evento")
        if not isinstance(evento, str) or not evento.strip():
            errores.append(f"{ubicacion}: efecto log sin 'evento' válido")
        _validar_iguales(efecto.get("iguales", {}), ubicacion=ubicacion, errores=errores)
    else:
        errores.append(f"{ubicacion}: tipo de efecto desconocido '{tipo}'")


def _validar_consistencia_tool_calling(
    *,
    prefijo: str,
    herramientas: list[dict[str, Any]],
    llamadas: list[tuple[str, dict[str, Any]]],
    errores: list[str],
) -> None:
    nombres_esperados = [
        herramienta.get("nombre")
        for herramienta in herramientas
        if isinstance(herramienta.get("nombre"), str)
    ]
    nombres_guion = [nombre for nombre, _ in llamadas]
    if len(herramientas) != len(llamadas) or nombres_esperados != nombres_guion:
        errores.append(
            f"{prefijo}: las herramientas esperadas {nombres_esperados} no coinciden con "
            f"las del guion_fake {nombres_guion}"
        )
        return
    for indice, (herramienta, (_, argumentos_guion)) in enumerate(
        zip(herramientas, llamadas, strict=True)
    ):
        pistas = herramienta.get("argumentos")
        if not isinstance(pistas, dict):
            continue
        for clave, valor in pistas.items():
            if clave not in argumentos_guion or argumentos_guion[clave] != valor:
                errores.append(
                    f"{prefijo}: las pistas de argumentos de '{nombres_esperados[indice]}' "
                    f"no coinciden con el guion_fake en '{clave}'"
                )


def validar_banco(datos: Any, *, nombre: str = "banco") -> list[str]:
    """Valida esquema, expectativas, consistencia con el guion y manifiesto de un banco."""
    errores: list[str] = []
    if not isinstance(datos, dict):
        return [f"{nombre}: el banco debe ser un objeto JSON"]

    if datos.get("schema_version") != SCHEMA_VERSION:
        errores.append(f"{nombre}: schema_version debe ser {SCHEMA_VERSION}")
    banco_id = datos.get("banco")
    if not isinstance(banco_id, str) or not banco_id.strip():
        errores.append(f"{nombre}: 'banco' debe ser texto no vacío")
    version = datos.get("version")
    if not _es_entero_positivo(version):
        errores.append(f"{nombre}: 'version' debe ser un entero >= 1")
    descripcion = datos.get("descripcion")
    if not isinstance(descripcion, str) or not descripcion.strip():
        errores.append(f"{nombre}: 'descripcion' debe ser texto no vacío")

    casos = datos.get("casos")
    if not isinstance(casos, list) or not casos:
        errores.append(f"{nombre}: 'casos' debe ser una lista no vacía")
        casos = []

    es_banco_memoria = banco_id == "memoria"
    es_banco_interrupcion = banco_id == "interrupcion"
    es_banco_latencia = banco_id == "latencia"
    ids_vistos: set[str] = set()
    for indice, caso in enumerate(casos):
        if not isinstance(caso, dict):
            errores.append(f"{nombre}: casos[{indice}] debe ser un objeto JSON")
            continue
        id_caso = caso.get("id")
        prefijo_base = (
            f"{nombre}: caso '{id_caso}'"
            if isinstance(id_caso, str) and id_caso
            else (f"{nombre}: casos[{indice}]")
        )
        if not isinstance(id_caso, str) or not _PATRON_ID.fullmatch(id_caso):
            errores.append(
                f"{prefijo_base}: 'id' debe ser texto estable que empiece por letra o número "
                "y use solo letras, números, '.', '_' o '-'"
            )
        elif id_caso in ids_vistos:
            errores.append(f"{nombre}: id de caso duplicado: '{id_caso}'")
        else:
            ids_vistos.add(id_caso)
        prefijo = (
            f"{nombre}: caso '{id_caso}'"
            if isinstance(id_caso, str) and id_caso
            else (f"{nombre}: casos[{indice}]")
        )

        categoria = caso.get("categoria")
        if not isinstance(categoria, str) or not categoria.strip():
            errores.append(f"{prefijo}: 'categoria' debe ser texto no vacío")
        enunciado = caso.get("enunciado")
        if not isinstance(enunciado, str) or not enunciado.strip():
            errores.append(f"{prefijo}: 'enunciado' debe ser texto no vacío")
        if "idioma" in caso and caso["idioma"] not in IDIOMAS:
            errores.append(f"{prefijo}: 'idioma' debe ser uno de {list(IDIOMAS)}")
        if "zona_horaria" in caso and (
            not isinstance(caso["zona_horaria"], str) or not caso["zona_horaria"].strip()
        ):
            errores.append(f"{prefijo}: 'zona_horaria' debe ser texto no vacío")
        if "notas" in caso and not isinstance(caso["notas"], str):
            errores.append(f"{prefijo}: 'notas' debe ser texto")

        if not es_banco_memoria and not es_banco_interrupcion:
            guion = caso.get("guion_fake")
            if not isinstance(guion, dict) or not guion:
                errores.append(f"{prefijo}: falta guion_fake para modo fake")
                guion = None
            else:
                _validar_guion_generico(guion, prefijo=prefijo, errores=errores)

            esperado = caso.get("esperado")
            if not isinstance(esperado, dict) or not esperado:
                errores.append(f"{prefijo}: esperado no puede estar vacío")
                esperado = None

            if banco_id == "tool_calling" and esperado is not None:
                herramientas = _validar_esperado_tool_calling(
                    esperado, prefijo=prefijo, errores=errores
                )
                if guion is not None:
                    llamadas = _validar_chat_replies(guion, prefijo=prefijo, errores=errores)
                    _validar_consistencia_tool_calling(
                        prefijo=prefijo,
                        herramientas=herramientas,
                        llamadas=llamadas,
                        errores=errores,
                    )

    if es_banco_memoria:
        from evals.memoria import validar_banco_memoria

        errores.extend(validar_banco_memoria(datos, nombre=nombre))
    elif es_banco_interrupcion:
        from evals.interrupcion import validar_banco_interrupcion

        errores.extend(validar_banco_interrupcion(datos, nombre=nombre))
    elif es_banco_latencia:
        from evals.latencia import validar_banco_latencia

        errores.extend(validar_banco_latencia(datos, nombre=nombre))

    manifiesto = datos.get("manifiesto")
    if not isinstance(manifiesto, dict):
        errores.append(
            f"{nombre}: falta manifiesto o no es un objeto (ejecuta python -m evals manifest)"
        )
    else:
        if manifiesto.get("algoritmo") != MANIFIESTO_ALGORITMO:
            errores.append(f"{nombre}: manifiesto.algoritmo debe ser '{MANIFIESTO_ALGORITMO}'")
        hash_declarado = manifiesto.get("sha256")
        hash_calculado = sha256_banco(datos)
        if not isinstance(hash_declarado, str) or hash_declarado != hash_calculado:
            errores.append(
                f"{nombre}: hash del manifiesto no coincide (declarado {hash_declarado}, "
                f"calculado {hash_calculado})"
            )
        if manifiesto.get("n_casos") != len(casos):
            errores.append(
                f"{nombre}: n_casos del manifiesto no coincide "
                f"({manifiesto.get('n_casos')} != {len(casos)})"
            )
        categorias_calculadas = _categorias_de(datos)
        if manifiesto.get("categorias") != categorias_calculadas:
            errores.append(
                f"{nombre}: categorias del manifiesto no coinciden "
                f"({manifiesto.get('categorias')} != {categorias_calculadas})"
            )
    return errores


def validar_archivo(ruta: Path) -> list[str]:
    """Valida un archivo de banco y devuelve una lista de errores legibles (vacía si OK)."""
    try:
        datos = cargar_banco(ruta)
    except ValueError as exc:
        return [str(exc)]
    return validar_banco(datos, nombre=ruta.name)


def validar_directorio(bancos_dir: Path = BANCOS_DIR) -> dict[Path, list[str]]:
    """Valida todos los bancos ``*.json`` del directorio indicado."""
    resultado: dict[Path, list[str]] = {}
    for ruta in sorted(bancos_dir.glob("*.json")):
        resultado[ruta] = validar_archivo(ruta)
    return resultado


def resumen_banco(banco: Mapping[str, Any]) -> dict[str, Any]:
    """Metadatos públicos del banco (id, versión, hash, n) para el resultado crudo."""
    casos = banco.get("casos")
    manifiesto = banco.get("manifiesto")
    hash_declarado = manifiesto.get("sha256") if isinstance(manifiesto, dict) else None
    return {
        "id": str(banco.get("banco", "")),
        "version": int(banco.get("version", 0)) if isinstance(banco.get("version"), int) else 0,
        "sha256": hash_declarado if isinstance(hash_declarado, str) else sha256_banco(banco),
        "n": len(casos) if isinstance(casos, list) else 0,
    }


def nombres_herramientas_esperadas(caso: Mapping[str, Any]) -> list[str]:
    """Nombres de las Herramientas esperadas de un caso (en orden)."""
    esperado = caso.get("esperado")
    if not isinstance(esperado, Mapping):
        return []
    herramientas = esperado.get("herramientas")
    if not isinstance(herramientas, Sequence) or isinstance(herramientas, str):
        return []
    nombres: list[str] = []
    for herramienta in herramientas:
        if isinstance(herramienta, Mapping):
            nombre = herramienta.get("nombre")
            if isinstance(nombre, str):
                nombres.append(nombre)
    return nombres
