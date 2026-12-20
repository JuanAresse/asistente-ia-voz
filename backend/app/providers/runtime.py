"""Adaptadores de ejecución del Proveedor: STT, chat con streaming y TTS."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import cast

from openai import AsyncOpenAI, AsyncStream
from openai.types.chat import ChatCompletionChunk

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


def resolver_desde_cliente(config: ProveedorConfig, settings: Settings) -> ProveedorResuelto:
    return ProveedorResuelto(
        base_url=resolver_base_url(config, settings.openai_base_url),
        clave=config.clave.get_secret_value().strip(),
        modelos=config.modelos,
        voces=config.voces,
        capacidades=capacidades_de(config),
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


async def stream_chat(
    proveedor: ProveedorResuelto,
    mensajes: list[dict[str, str]],
    *,
    timeout_seconds: float = 90.0,
) -> AsyncIterator[str]:
    client = _cliente(proveedor, timeout_seconds)
    try:
        stream = await client.chat.completions.create(
            model=proveedor.modelos.chat,
            messages=mensajes,  # type: ignore[arg-type]
            stream=True,
        )
        async for chunk in cast(AsyncStream[ChatCompletionChunk], stream):
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta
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
