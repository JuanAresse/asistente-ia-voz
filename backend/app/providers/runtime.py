"""Adaptadores de ejecución del Proveedor: STT, chat con streaming y TTS."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, cast

from openai import AsyncOpenAI, AsyncStream
from openai.types.chat import (
    ChatCompletionChunk,
    ChatCompletionMessageParam,
    ChatCompletionToolParam,
)

from app.config import Settings
from app.providers.config import (
    CapacidadesProveedor,
    ModelosProveedor,
    ProveedorConfig,
    VocesProveedor,
)
from app.providers.openai_provider import (
    ProveedorError,
    capacidades_de,
    codigo_error_proveedor,
    resolver_base_url,
)


@dataclass(frozen=True)
class ProveedorResuelto:
    base_url: str
    clave: str
    modelos: ModelosProveedor
    voces: VocesProveedor
    capacidades: CapacidadesProveedor
    dimensiones_embeddings: int = 1536


def resolver_desde_cliente(config: ProveedorConfig, settings: Settings) -> ProveedorResuelto:
    return ProveedorResuelto(
        base_url=resolver_base_url(config, settings.openai_base_url),
        clave=config.clave.get_secret_value().strip(),
        modelos=config.modelos,
        voces=config.voces,
        capacidades=capacidades_de(config),
        dimensiones_embeddings=settings.embeddings_dimension,
    )


def resolver_desde_servidor(settings: Settings) -> ProveedorResuelto:
    clave = settings.clave_servidor
    if clave is None:
        raise ValueError("El servidor no tiene Clave configurada")
    return ProveedorResuelto(
        base_url=settings.openai_base_url,
        clave=clave,
        modelos=ModelosProveedor(
            chat=settings.default_chat_model,
            stt=settings.default_stt_model,
            tts=settings.default_tts_model,
            embeddings=settings.default_embeddings_model,
        ),
        voces=VocesProveedor(es=settings.default_tts_voice_es, en=settings.default_tts_voice_en),
        capacidades=CapacidadesProveedor(
            chat=True, stt=True, tts=True, embeddings=True, busqueda_web_nativa=True
        ),
        dimensiones_embeddings=settings.embeddings_dimension,
    )


def _cliente(proveedor: ProveedorResuelto, timeout_seconds: float) -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=proveedor.clave,
        base_url=proveedor.base_url,
        timeout=timeout_seconds,
        max_retries=0,
    )


def _extension_para(mime: str) -> str:
    if "wav" in mime:
        return "wav"
    if "ogg" in mime:
        return "ogg"
    if "mp4" in mime or "m4a" in mime:
        return "m4a"
    if "mpeg" in mime or "mp3" in mime:
        return "mp3"
    return "webm"


def _como_error_proveedor(exc: Exception) -> ProveedorError | None:
    codigo = codigo_error_proveedor(exc)
    if codigo is None:
        return None
    return ProveedorError(codigo)


async def transcribir(
    proveedor: ProveedorResuelto,
    *,
    audio: bytes,
    mime: str,
    idioma: str,
    timeout_seconds: float = 60.0,
) -> str:
    client = _cliente(proveedor, timeout_seconds)
    try:
        respuesta = await client.audio.transcriptions.create(
            model=proveedor.modelos.stt,
            file=(f"turno.{_extension_para(mime)}", audio, mime),
            language=idioma,
        )
    except Exception as exc:
        error = _como_error_proveedor(exc)
        if error is None:
            raise
        raise error from exc
    finally:
        await client.close()
    return (respuesta.text or "").strip()


@dataclass(frozen=True)
class DeltaTexto:
    """Fragmento de texto del asistente recibido en streaming."""

    texto: str


@dataclass(frozen=True)
class LlamadaHerramienta:
    """Llamada a una Herramienta solicitada por el modelo (argumentos JSON en bruto)."""

    id: str
    nombre: str
    argumentos: str


EventoChat = DeltaTexto | LlamadaHerramienta


async def stream_chat_eventos(
    proveedor: ProveedorResuelto,
    mensajes: list[dict[str, Any]],
    *,
    herramientas: list[dict[str, Any]] | None = None,
    timeout_seconds: float = 90.0,
) -> AsyncIterator[EventoChat]:
    """Un paso de chat en streaming: emite texto y, al final, las llamadas a Herramientas."""
    client = _cliente(proveedor, timeout_seconds)
    parciales: dict[int, dict[str, str]] = {}
    try:
        stream: AsyncStream[ChatCompletionChunk]
        if herramientas:
            stream = await client.chat.completions.create(
                model=proveedor.modelos.chat,
                messages=cast(list[ChatCompletionMessageParam], mensajes),
                stream=True,
                tools=cast(list[ChatCompletionToolParam], herramientas),
                tool_choice="auto",
            )
        else:
            stream = await client.chat.completions.create(
                model=proveedor.modelos.chat,
                messages=cast(list[ChatCompletionMessageParam], mensajes),
                stream=True,
            )
        async for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta.content:
                yield DeltaTexto(delta.content)
            for llamada in delta.tool_calls or []:
                actual = parciales.setdefault(
                    llamada.index, {"id": "", "nombre": "", "argumentos": ""}
                )
                if llamada.id:
                    actual["id"] = llamada.id
                if llamada.function is not None:
                    if llamada.function.name:
                        actual["nombre"] += llamada.function.name
                    if llamada.function.arguments:
                        actual["argumentos"] += llamada.function.arguments
        for indice in sorted(parciales):
            datos = parciales[indice]
            yield LlamadaHerramienta(
                id=datos["id"] or f"call_{indice}",
                nombre=datos["nombre"],
                argumentos=datos["argumentos"],
            )
    except Exception as exc:
        error = _como_error_proveedor(exc)
        if error is None:
            raise
        raise error from exc
    finally:
        await client.close()


async def completar_chat(
    proveedor: ProveedorResuelto,
    mensajes: list[dict[str, str]],
    *,
    timeout_seconds: float = 60.0,
) -> str:
    """Llamada de chat sin streaming (p. ej. para el resumen rodante)."""
    client = _cliente(proveedor, timeout_seconds)
    try:
        respuesta = await client.chat.completions.create(
            model=proveedor.modelos.chat,
            messages=mensajes,  # type: ignore[arg-type]
        )
    except Exception as exc:
        error = _como_error_proveedor(exc)
        if error is None:
            raise
        raise error from exc
    finally:
        await client.close()
    if not respuesta.choices:
        return ""
    return (respuesta.choices[0].message.content or "").strip()


async def completar_chat_estructurado(
    proveedor: ProveedorResuelto,
    mensajes: list[dict[str, str]],
    *,
    nombre_esquema: str,
    esquema: dict[str, Any],
    timeout_seconds: float = 60.0,
) -> str:
    """Chat sin streaming con salida JSON estructurada (`response_format` json_schema)."""
    client = _cliente(proveedor, timeout_seconds)
    formato: Any = {
        "type": "json_schema",
        "json_schema": {
            "name": nombre_esquema,
            "strict": True,
            "schema": esquema,
        },
    }
    try:
        respuesta = await client.chat.completions.create(
            model=proveedor.modelos.chat,
            messages=mensajes,  # type: ignore[arg-type]
            response_format=formato,
        )
    except Exception as exc:
        error = _como_error_proveedor(exc)
        if error is None:
            raise
        raise error from exc
    finally:
        await client.close()
    if not respuesta.choices:
        return ""
    return (respuesta.choices[0].message.content or "").strip()


async def crear_embeddings(
    proveedor: ProveedorResuelto,
    textos: list[str],
    *,
    timeout_seconds: float = 60.0,
) -> list[list[float]]:
    """Obtiene embeddings para una lista de textos con el modelo configurado."""
    if not textos:
        return []
    client = _cliente(proveedor, timeout_seconds)
    try:
        respuesta = await client.embeddings.create(
            model=proveedor.modelos.embeddings,
            input=textos,
            dimensions=proveedor.dimensiones_embeddings,
        )
    except Exception as exc:
        error = _como_error_proveedor(exc)
        if error is None:
            raise
        raise error from exc
    finally:
        await client.close()
    datos = sorted(respuesta.data, key=lambda item: item.index)
    if len(datos) != len(textos):
        raise ProveedorError("peticion_invalida")
    return [[float(valor) for valor in item.embedding] for item in datos]


async def sintetizar(
    proveedor: ProveedorResuelto,
    *,
    texto: str,
    idioma: str,
    timeout_seconds: float = 60.0,
) -> bytes:
    voz = proveedor.voces.es if idioma == "es" else proveedor.voces.en
    client = _cliente(proveedor, timeout_seconds)
    try:
        respuesta = await client.audio.speech.create(
            model=proveedor.modelos.tts,
            voice=voz,
            input=texto,
            response_format="wav",
        )
    except Exception as exc:
        error = _como_error_proveedor(exc)
        if error is None:
            raise
        raise error from exc
    finally:
        await client.close()
    return respuesta.content
