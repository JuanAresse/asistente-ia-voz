"""Adaptadores de ejecución del Proveedor: STT, chat con streaming y TTS."""

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Any, Literal, cast
from urllib.parse import urlsplit

import httpx
from openai import AsyncOpenAI, AsyncStream
from openai.types.chat import (
    ChatCompletionChunk,
    ChatCompletionMessageParam,
    ChatCompletionToolParam,
)
from openai.types.responses import (
    Response,
    ResponseFunctionWebSearch,
    ResponseOutputMessage,
    ResponseOutputText,
    ToolParam,
)
from openai.types.responses.response_function_web_search import ActionSearch
from openai.types.responses.response_output_text import AnnotationURLCitation

from app.config import Settings
from app.observability.metricas import MedidorUso, OperacionUso, UsoTokens
from app.observability.trazas import (
    OPERACION_CHAT,
    OPERACION_EMBEDDINGS,
    SPAN_STT,
    SPAN_TTS,
    TRAZAS_NOOP,
    SpanVox,
    Trazas,
    nombre_proveedor_genai,
)
from app.providers.config import (
    CapacidadesProveedor,
    CodigoErrorProveedor,
    ModelosProveedor,
    ProveedorConfig,
    VocesProveedor,
)
from app.providers.openai_provider import (
    ProveedorError,
    capacidades_de,
    error_proveedor_desde_excepcion,
    resolver_base_url,
)

BusquedaWebModo = Literal["nativa", "opencode", "ninguna"]

_MODO_BUSQUEDA_WEB_SERVIDOR: dict[str, BusquedaWebModo] = {
    "openai": "nativa",
    "opencode": "opencode",
    "none": "ninguna",
}


@dataclass(frozen=True)
class ProveedorResuelto:
    base_url: str
    clave: str
    modelos: ModelosProveedor
    voces: VocesProveedor
    capacidades: CapacidadesProveedor
    dimensiones_embeddings: int = 1536
    busqueda_web_modo: BusquedaWebModo = "nativa"
    web_search_url: str | None = None
    session_id: str | None = None


def resolver_desde_cliente(config: ProveedorConfig, settings: Settings) -> ProveedorResuelto:
    capacidades = capacidades_de(config)
    return ProveedorResuelto(
        base_url=resolver_base_url(config, settings.openai_base_url),
        clave=config.clave.get_secret_value().strip(),
        modelos=config.modelos,
        voces=config.voces,
        capacidades=capacidades,
        dimensiones_embeddings=settings.embeddings_dimension,
        busqueda_web_modo="nativa" if capacidades.busqueda_web_nativa else "ninguna",
    )


def resolver_desde_servidor(
    settings: Settings, *, session_id: str | None = None
) -> ProveedorResuelto:
    clave = settings.clave_servidor
    if clave is None:
        raise ValueError("El servidor no tiene Clave configurada")
    modo_busqueda = _MODO_BUSQUEDA_WEB_SERVIDOR[settings.web_search_provider]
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
            chat=True,
            stt=True,
            tts=True,
            embeddings=True,
            busqueda_web_nativa=modo_busqueda != "ninguna",
        ),
        dimensiones_embeddings=settings.embeddings_dimension,
        busqueda_web_modo=modo_busqueda,
        web_search_url=settings.opencode_web_search_url if modo_busqueda == "opencode" else None,
        session_id=session_id,
    )


def _cliente(proveedor: ProveedorResuelto, timeout_seconds: float) -> AsyncOpenAI:
    default_headers = {"x-opencode-session": proveedor.session_id} if proveedor.session_id else None
    return AsyncOpenAI(
        api_key=proveedor.clave,
        base_url=proveedor.base_url,
        timeout=timeout_seconds,
        max_retries=0,
        default_headers=default_headers,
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


async def transcribir(
    proveedor: ProveedorResuelto,
    *,
    audio: bytes,
    mime: str,
    idioma: str,
    timeout_seconds: float = 60.0,
    metricas: MedidorUso | None = None,
    trazas: Trazas | None = None,
) -> str:
    trazas_activas = trazas if trazas is not None else TRAZAS_NOOP
    client = _cliente(proveedor, timeout_seconds)
    with trazas_activas.abrir_span(
        SPAN_STT,
        atributos={
            "vox.stt.modelo": proveedor.modelos.stt,
            "vox.stt.mime": mime,
            "vox.stt.audio_bytes": len(audio),
            "vox.stt.idioma": idioma,
        },
        tipo="cliente",
    ) as span:
        try:
            try:
                respuesta = await client.audio.transcriptions.create(
                    model=proveedor.modelos.stt,
                    file=(f"turno.{_extension_para(mime)}", audio, mime),
                    language=idioma,
                )
            except Exception as exc:
                error = error_proveedor_desde_excepcion(exc)
                span.marcar_error(error.code)
                raise error from exc
            finally:
                await client.close()
        finally:
            span.poner_duracion("vox.stt.duracion_ms")
        if metricas is not None:
            metricas.sumar_uso("stt", UsoTokens.desde(getattr(respuesta, "usage", None)))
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


def _atributos_llm(
    proveedor: ProveedorResuelto,
    *,
    operacion: str,
    conversacion_id: str | None,
    streaming: bool = False,
    tipo_salida: str | None = None,
) -> dict[str, Any]:
    atributos: dict[str, Any] = {
        "gen_ai.operation.name": OPERACION_CHAT,
        "gen_ai.provider.name": nombre_proveedor_genai(proveedor.modelos.chat, proveedor.base_url),
        "gen_ai.request.model": proveedor.modelos.chat,
        "gen_ai.conversation.id": conversacion_id,
        "vox.llm.operacion": operacion,
    }
    if streaming:
        atributos["gen_ai.request.stream"] = True
    if tipo_salida is not None:
        atributos["gen_ai.output.type"] = tipo_salida
    return atributos


def _texto_no_vacio(valor: object) -> str | None:
    return valor if isinstance(valor, str) and valor.strip() else None


def _poner_respuesta_llm(
    span: SpanVox,
    *,
    uso: UsoTokens | None,
    modelo_respuesta: object,
    finish_reason: object,
) -> None:
    span.poner_si("gen_ai.response.model", _texto_no_vacio(modelo_respuesta))
    if isinstance(finish_reason, str) and finish_reason:
        span.poner("gen_ai.response.finish_reasons", [finish_reason])
    if uso is not None:
        span.poner_si("gen_ai.usage.input_tokens", uso.entrada_tokens)
        span.poner_si("gen_ai.usage.output_tokens", uso.salida_tokens)


async def stream_chat_eventos(
    proveedor: ProveedorResuelto,
    mensajes: list[dict[str, Any]],
    *,
    herramientas: list[dict[str, Any]] | None = None,
    timeout_seconds: float = 90.0,
    metricas: MedidorUso | None = None,
    trazas: Trazas | None = None,
    conversacion_id: str | None = None,
) -> AsyncGenerator[EventoChat, None]:
    """Un paso de chat en streaming: emite texto y, al final, las llamadas a Herramientas."""
    trazas_activas = trazas if trazas is not None else TRAZAS_NOOP
    client = _cliente(proveedor, timeout_seconds)
    # El span no se hace actual: el generador se suspende en cada delta y los spans
    # de TTS que origine el llamador deben colgar del Turno, no de la llamada al LLM.
    span = trazas_activas.iniciar_span(
        f"chat {proveedor.modelos.chat}",
        atributos=_atributos_llm(
            proveedor,
            operacion="chat",
            conversacion_id=conversacion_id,
            streaming=True,
        ),
        tipo="cliente",
    )
    parciales: dict[int, dict[str, str]] = {}
    uso: UsoTokens | None = None
    modelo_respuesta: str | None = None
    finish_reason: str | None = None
    try:
        stream: AsyncStream[ChatCompletionChunk]
        if herramientas:
            stream = await client.chat.completions.create(
                model=proveedor.modelos.chat,
                messages=cast(list[ChatCompletionMessageParam], mensajes),
                stream=True,
                stream_options={"include_usage": True},
                tools=cast(list[ChatCompletionToolParam], herramientas),
                tool_choice="auto",
            )
        else:
            stream = await client.chat.completions.create(
                model=proveedor.modelos.chat,
                messages=cast(list[ChatCompletionMessageParam], mensajes),
                stream=True,
                stream_options={"include_usage": True},
            )
        async for chunk in stream:
            if chunk.usage is not None:
                uso = UsoTokens.desde(chunk.usage) or uso
            if chunk.model:
                modelo_respuesta = chunk.model
            if not chunk.choices:
                continue
            eleccion = chunk.choices[0]
            if eleccion.finish_reason:
                finish_reason = eleccion.finish_reason
            delta = eleccion.delta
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
        error = error_proveedor_desde_excepcion(exc)
        span.marcar_error(error.code)
        raise error from exc
    finally:
        _poner_respuesta_llm(
            span,
            uso=uso,
            modelo_respuesta=modelo_respuesta,
            finish_reason=finish_reason,
        )
        span.terminar()
        if metricas is not None:
            metricas.sumar_uso("chat", uso)
        await client.close()


@dataclass(frozen=True)
class FuenteWeb:
    """Fuente citada por la búsqueda web nativa del Proveedor."""

    titulo: str
    url: str

    def como_dict(self) -> dict[str, str]:
        return {"titulo": self.titulo, "url": self.url}


@dataclass(frozen=True)
class RespuestaBusquedaWeb:
    """Respuesta de la herramienta nativa de búsqueda web con sus fuentes citadas."""

    texto: str
    fuentes: list[FuenteWeb]


def _es_url_web(url: str) -> bool:
    try:
        partes = urlsplit(url)
    except ValueError:
        return False
    return partes.scheme in {"http", "https"} and bool(partes.netloc)


def _extraer_fuentes(respuesta: Response) -> list[FuenteWeb]:
    fuentes: list[FuenteWeb] = []
    vistas: set[str] = set()

    def agregar(titulo: object, url: object) -> None:
        if not isinstance(url, str):
            return
        limpia = url.strip()
        if not limpia or limpia in vistas or not _es_url_web(limpia):
            return
        vistas.add(limpia)
        titulo_limpio = titulo.strip() if isinstance(titulo, str) else ""
        fuentes.append(FuenteWeb(titulo=(titulo_limpio or limpia)[:300], url=limpia[:2000]))

    for elemento in respuesta.output:
        if isinstance(elemento, ResponseOutputMessage):
            for contenido in elemento.content:
                if not isinstance(contenido, ResponseOutputText):
                    continue
                for anotacion in contenido.annotations:
                    if isinstance(anotacion, AnnotationURLCitation):
                        agregar(anotacion.title, anotacion.url)
    for elemento in respuesta.output:
        if isinstance(elemento, ResponseFunctionWebSearch):
            accion = elemento.action
            if isinstance(accion, ActionSearch) and accion.sources:
                for fuente in accion.sources:
                    agregar(None, fuente.url)
    return fuentes


async def buscar_web_nativa(
    proveedor: ProveedorResuelto,
    *,
    consulta: str,
    idioma: str,
    timeout_seconds: float = 60.0,
) -> RespuestaBusquedaWeb:
    """Ejecuta la herramienta nativa de búsqueda web con la Responses API de OpenAI."""
    if idioma == "en":
        instrucciones = (
            "Search the web for the user's query and answer briefly and naturally in English, "
            "without markdown. Base the answer only on the search results and cite the sources."
        )
    else:
        instrucciones = (
            "Busca en la web la consulta del Usuario y responde de forma breve y natural en "
            "español, sin markdown. Basa la respuesta solo en los resultados de búsqueda y cita "
            "las fuentes."
        )
    client = _cliente(proveedor, timeout_seconds)
    try:
        respuesta = await client.responses.create(
            model=proveedor.modelos.chat,
            input=consulta,
            instructions=instrucciones,
            tools=cast(list[ToolParam], [{"type": "web_search"}]),
        )
    except Exception as exc:
        raise error_proveedor_desde_excepcion(exc) from exc
    finally:
        await client.close()
    return RespuestaBusquedaWeb(
        texto=(respuesta.output_text or "").strip(),
        fuentes=_extraer_fuentes(respuesta),
    )


MAX_RESULTADOS_BUSQUEDA_OPENCODE = 8
MAX_CARACTERES_POR_RESULTADO = 1000


def _codigo_error_busqueda_http(status_code: int) -> CodigoErrorProveedor:
    if status_code == 401:
        return "clave_invalida"
    if status_code == 402:
        return "sin_saldo"
    if status_code == 429:
        return "limite_velocidad"
    if status_code >= 500:
        return "proveedor_no_disponible"
    return "peticion_invalida"


def _retry_after_busqueda(valor: str | None) -> int:
    try:
        segundos = int(float((valor or "").strip()))
    except ValueError:
        return 5
    return max(1, min(segundos, 3600))


async def buscar_web_opencode(
    proveedor: ProveedorResuelto,
    *,
    consulta: str,
    idioma: str,
    timeout_seconds: float = 60.0,
) -> RespuestaBusquedaWeb:
    """Ejecuta una búsqueda web con la API HTTP de OpenCode Console."""
    del idioma  # La API de OpenCode busca igual en cualquier idioma; el modelo responde en el suyo.
    if not proveedor.web_search_url:
        raise ProveedorError("peticion_invalida")
    headers = {
        "Authorization": f"Bearer {proveedor.clave}",
        "Content-Type": "application/json",
    }
    if proveedor.session_id:
        headers["x-opencode-session"] = proveedor.session_id
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            response = await client.post(
                proveedor.web_search_url,
                headers=headers,
                json={"query": consulta},
            )
    except httpx.TimeoutException as exc:
        raise ProveedorError("tiempo_agotado") from exc
    except httpx.HTTPError as exc:
        raise ProveedorError("proveedor_no_disponible") from exc
    if response.status_code != 200:
        codigo = _codigo_error_busqueda_http(response.status_code)
        retry_after = (
            _retry_after_busqueda(response.headers.get("retry-after"))
            if codigo == "limite_velocidad"
            else None
        )
        raise ProveedorError(codigo, retry_after=retry_after)
    try:
        datos = response.json()
    except ValueError as exc:
        raise ProveedorError("peticion_invalida") from exc
    if not isinstance(datos, dict) or not isinstance(datos.get("results"), list):
        return RespuestaBusquedaWeb(texto="", fuentes=[])
    fuentes: list[FuenteWeb] = []
    bloques: list[str] = []
    vistas: set[str] = set()
    for elemento in datos["results"]:
        if len(fuentes) >= MAX_RESULTADOS_BUSQUEDA_OPENCODE:
            break
        if not isinstance(elemento, dict):
            continue
        url_bruta = elemento.get("url")
        if not isinstance(url_bruta, str):
            continue
        url = url_bruta.strip()
        if not url or url in vistas or not _es_url_web(url):
            continue
        titulo_bruto = elemento.get("title")
        titulo = " ".join(titulo_bruto.split()) if isinstance(titulo_bruto, str) else ""
        titulo = (titulo or url)[:300]
        contenido_bruto = elemento.get("content")
        contenido = " ".join(contenido_bruto.split()) if isinstance(contenido_bruto, str) else ""
        if len(contenido) > MAX_CARACTERES_POR_RESULTADO:
            contenido = contenido[:MAX_CARACTERES_POR_RESULTADO].rstrip() + "…"
        vistas.add(url)
        fuentes.append(FuenteWeb(titulo=titulo, url=url[:2000]))
        bloque = f"[{len(fuentes)}] {titulo}\n{url}"
        if contenido:
            bloque = f"{bloque}\n{contenido}"
        bloques.append(bloque)
    return RespuestaBusquedaWeb(texto="\n\n".join(bloques), fuentes=fuentes)


async def completar_chat(
    proveedor: ProveedorResuelto,
    mensajes: list[dict[str, str]],
    *,
    timeout_seconds: float = 60.0,
    metricas: MedidorUso | None = None,
    operacion: OperacionUso = "chat",
    trazas: Trazas | None = None,
    conversacion_id: str | None = None,
) -> str:
    """Llamada de chat sin streaming (p. ej. para el resumen rodante)."""
    trazas_activas = trazas if trazas is not None else TRAZAS_NOOP
    client = _cliente(proveedor, timeout_seconds)
    with trazas_activas.abrir_span(
        f"chat {proveedor.modelos.chat}",
        atributos=_atributos_llm(
            proveedor,
            operacion=operacion,
            conversacion_id=conversacion_id,
        ),
        tipo="cliente",
    ) as span:
        try:
            respuesta = await client.chat.completions.create(
                model=proveedor.modelos.chat,
                messages=mensajes,  # type: ignore[arg-type]
            )
        except Exception as exc:
            error = error_proveedor_desde_excepcion(exc)
            span.marcar_error(error.code)
            raise error from exc
        finally:
            await client.close()
        uso = UsoTokens.desde(respuesta.usage)
        if metricas is not None:
            metricas.sumar_uso(operacion, uso)
        finish_reason = respuesta.choices[0].finish_reason if respuesta.choices else None
        _poner_respuesta_llm(
            span,
            uso=uso,
            modelo_respuesta=getattr(respuesta, "model", None),
            finish_reason=finish_reason,
        )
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
    metricas: MedidorUso | None = None,
    operacion: OperacionUso = "chat",
    trazas: Trazas | None = None,
    conversacion_id: str | None = None,
) -> str:
    """Chat sin streaming con salida JSON estructurada (`response_format` json_schema)."""
    trazas_activas = trazas if trazas is not None else TRAZAS_NOOP
    client = _cliente(proveedor, timeout_seconds)
    formato: Any = {
        "type": "json_schema",
        "json_schema": {
            "name": nombre_esquema,
            "strict": True,
            "schema": esquema,
        },
    }
    with trazas_activas.abrir_span(
        f"chat {proveedor.modelos.chat}",
        atributos=_atributos_llm(
            proveedor,
            operacion=operacion,
            conversacion_id=conversacion_id,
            tipo_salida="json",
        ),
        tipo="cliente",
    ) as span:
        try:
            respuesta = await client.chat.completions.create(
                model=proveedor.modelos.chat,
                messages=mensajes,  # type: ignore[arg-type]
                response_format=formato,
            )
        except Exception as exc:
            error = error_proveedor_desde_excepcion(exc)
            span.marcar_error(error.code)
            raise error from exc
        finally:
            await client.close()
        uso = UsoTokens.desde(respuesta.usage)
        if metricas is not None:
            metricas.sumar_uso(operacion, uso)
        finish_reason = respuesta.choices[0].finish_reason if respuesta.choices else None
        _poner_respuesta_llm(
            span,
            uso=uso,
            modelo_respuesta=getattr(respuesta, "model", None),
            finish_reason=finish_reason,
        )
        if not respuesta.choices:
            return ""
        return (respuesta.choices[0].message.content or "").strip()


async def crear_embeddings(
    proveedor: ProveedorResuelto,
    textos: list[str],
    *,
    timeout_seconds: float = 60.0,
    metricas: MedidorUso | None = None,
    trazas: Trazas | None = None,
    proposito: str | None = None,
) -> list[list[float]]:
    """Obtiene embeddings para una lista de textos con el modelo configurado.

    Exporta un span `gen_ai.client.embeddings` (`embeddings {modelo}`, kind CLIENT)
    con modelo, dimensión, número de entradas y tokens de entrada cuando el Proveedor
    los reporta; nunca registra los textos ni los vectores.
    """
    if not textos:
        return []
    trazas_activas = trazas if trazas is not None else TRAZAS_NOOP
    atributos: dict[str, Any] = {
        "gen_ai.operation.name": OPERACION_EMBEDDINGS,
        "gen_ai.provider.name": nombre_proveedor_genai(proveedor.modelos.chat, proveedor.base_url),
        "gen_ai.request.model": proveedor.modelos.embeddings,
        "gen_ai.embeddings.dimension.count": proveedor.dimensiones_embeddings,
        "vox.embeddings.entradas": len(textos),
        "vox.embeddings.proposito": proposito,
    }
    client = _cliente(proveedor, timeout_seconds)
    with trazas_activas.abrir_span(
        f"embeddings {proveedor.modelos.embeddings}", atributos=atributos, tipo="cliente"
    ) as span:
        try:
            try:
                respuesta = await client.embeddings.create(
                    model=proveedor.modelos.embeddings,
                    input=textos,
                    dimensions=proveedor.dimensiones_embeddings,
                )
            except Exception as exc:
                error = error_proveedor_desde_excepcion(exc)
                span.marcar_error(error.code)
                raise error from exc
            finally:
                await client.close()
            uso = UsoTokens.desde(getattr(respuesta, "usage", None))
            if uso is not None:
                span.poner_si("gen_ai.usage.input_tokens", uso.entrada_tokens)
            if metricas is not None:
                metricas.sumar_uso("embeddings", uso)
            datos = sorted(respuesta.data, key=lambda item: item.index)
            if len(datos) != len(textos):
                span.marcar_error("peticion_invalida")
                raise ProveedorError("peticion_invalida")
            return [[float(valor) for valor in item.embedding] for item in datos]
        finally:
            span.poner_duracion("vox.embeddings.duracion_ms")


async def sintetizar(
    proveedor: ProveedorResuelto,
    *,
    texto: str,
    idioma: str,
    timeout_seconds: float = 60.0,
    metricas: MedidorUso | None = None,
    trazas: Trazas | None = None,
) -> bytes:
    voz = proveedor.voces.es if idioma == "es" else proveedor.voces.en
    trazas_activas = trazas if trazas is not None else TRAZAS_NOOP
    client = _cliente(proveedor, timeout_seconds)
    with trazas_activas.abrir_span(
        SPAN_TTS,
        atributos={
            "vox.tts.modelo": proveedor.modelos.tts,
            "vox.tts.voz": voz,
            "vox.tts.idioma": idioma,
            "vox.tts.caracteres": len(texto),
        },
        tipo="cliente",
    ) as span:
        try:
            try:
                respuesta = await client.audio.speech.create(
                    model=proveedor.modelos.tts,
                    voice=voz,
                    input=texto,
                    response_format="wav",
                )
            except Exception as exc:
                error = error_proveedor_desde_excepcion(exc)
                span.marcar_error(error.code)
                raise error from exc
            finally:
                await client.close()
        finally:
            span.poner_duracion("vox.tts.duracion_ms")
        span.poner("vox.tts.audio_bytes", len(respuesta.content))
        if metricas is not None:
            metricas.sumar_uso("tts", UsoTokens.desde(getattr(respuesta, "usage", None)))
        return respuesta.content
