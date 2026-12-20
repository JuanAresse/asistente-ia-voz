from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import openai
from openai import AsyncOpenAI

from app.providers.config import CapacidadesProveedor, CodigoErrorProveedor, ProveedorConfig

RETRY_AFTER_POR_DEFECTO_SEGUNDOS = 5


class ProveedorError(Exception):
    """Fallo de credenciales o comunicación con el Proveedor, con código estable."""

    def __init__(
        self,
        code: CodigoErrorProveedor,
        *,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.retry_after = retry_after


def resolver_base_url(config: ProveedorConfig, base_url_por_defecto: str) -> str:
    if config.preset == "openai" or not config.base_url:
        return base_url_por_defecto
    return config.base_url


def _codigo_desde_estado(status_code: int) -> CodigoErrorProveedor:
    if status_code == 402:
        return "sin_saldo"
    if status_code == 429:
        return "limite_velocidad"
    if status_code == 401:
        return "clave_invalida"
    if status_code >= 500:
        return "proveedor_no_disponible"
    return "peticion_invalida"


def _es_sin_saldo(exc: openai.RateLimitError) -> bool:
    """OpenAI señala el saldo agotado como 429 con código `insufficient_quota`."""
    if exc.code == "insufficient_quota":
        return True
    body = exc.body
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict) and error.get("code") == "insufficient_quota":
            return True
    return False


def codigo_error_proveedor(exc: Exception) -> CodigoErrorProveedor | None:
    """Traduce una excepción del SDK de OpenAI a un código estable; None si no es suya."""
    if isinstance(exc, openai.AuthenticationError):
        return "clave_invalida"
    if isinstance(exc, openai.RateLimitError):
        return "sin_saldo" if _es_sin_saldo(exc) else "limite_velocidad"
    if isinstance(exc, openai.APITimeoutError):
        return "tiempo_agotado"
    if isinstance(exc, openai.APIConnectionError):
        return "proveedor_no_disponible"
    if isinstance(exc, openai.APIStatusError):
        return _codigo_desde_estado(exc.status_code)
    if isinstance(exc, openai.APIError):
        return "proveedor_no_disponible"
    return None


def _parsear_retry_after(valor: str | None) -> int | None:
    if valor is None:
        return None
    limpio = valor.strip()
    if not limpio:
        return None
    try:
        segundos = int(float(limpio))
    except ValueError:
        try:
            momento = parsedate_to_datetime(limpio)
        except (TypeError, ValueError, IndexError):
            return None
        if momento.tzinfo is None:
            momento = momento.replace(tzinfo=UTC)
        segundos = int((momento - datetime.now(UTC)).total_seconds())
    if segundos <= 0:
        return 1
    return min(segundos, 3600)


def retry_after_de_error(exc: Exception) -> int | None:
    """Extrae `Retry-After` de una respuesta del Proveedor, si existe."""
    if not isinstance(exc, openai.APIStatusError):
        return None
    response = exc.response
    if response is None:
        return None
    return _parsear_retry_after(response.headers.get("retry-after"))


def error_proveedor_desde_excepcion(exc: Exception) -> ProveedorError:
    """Convierte cualquier fallo del Proveedor en un error tipificado sin detalles internos."""
    codigo = codigo_error_proveedor(exc) or "proveedor_no_disponible"
    retry_after: int | None = None
    if codigo == "limite_velocidad":
        retry_after = retry_after_de_error(exc) or RETRY_AFTER_POR_DEFECTO_SEGUNDOS
    return ProveedorError(codigo, retry_after=retry_after)


def capacidades_de(config: ProveedorConfig) -> CapacidadesProveedor:
    if config.preset == "openai":
        return CapacidadesProveedor(
            chat=True,
            stt=True,
            tts=True,
            embeddings=True,
            busqueda_web_nativa=config.usar_busqueda_web_nativa,
        )
    declaradas = config.capacidades_declaradas
    return CapacidadesProveedor(
        chat=True,
        stt=declaradas.stt,
        tts=declaradas.tts,
        embeddings=declaradas.embeddings,
        busqueda_web_nativa=False,
    )


async def validar_proveedor(
    config: ProveedorConfig, *, base_url_por_defecto: str, timeout_seconds: float
) -> CapacidadesProveedor:
    """Comprueba la Clave con una llamada mínima al chat y declara las capacidades del Proveedor."""
    client = AsyncOpenAI(
        api_key=config.clave.get_secret_value().strip(),
        base_url=resolver_base_url(config, base_url_por_defecto),
        timeout=timeout_seconds,
        max_retries=0,
    )
    try:
        await client.chat.completions.create(
            model=config.modelos.chat,
            messages=[{"role": "user", "content": "ping"}],
            max_tokens=1,
        )
    except Exception as exc:
        raise error_proveedor_desde_excepcion(exc) from exc
    finally:
        await client.close()
    return capacidades_de(config)
