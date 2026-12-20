import openai
from openai import AsyncOpenAI

from app.providers.config import CapacidadesProveedor, CodigoErrorProveedor, ProveedorConfig


class ProveedorError(Exception):
    """Fallo de credenciales o comunicación con el Proveedor, con código estable."""

    def __init__(self, code: CodigoErrorProveedor) -> None:
        super().__init__(code)
        self.code = code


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


def _capacidades(config: ProveedorConfig) -> CapacidadesProveedor:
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
    except openai.AuthenticationError as exc:
        raise ProveedorError("clave_invalida") from exc
    except openai.RateLimitError as exc:
        raise ProveedorError("sin_saldo" if _es_sin_saldo(exc) else "limite_velocidad") from exc
    except openai.APITimeoutError as exc:
        raise ProveedorError("tiempo_agotado") from exc
    except openai.APIConnectionError as exc:
        raise ProveedorError("proveedor_no_disponible") from exc
    except openai.APIStatusError as exc:
        raise ProveedorError(_codigo_desde_estado(exc.status_code)) from exc
    finally:
        await client.close()
    return _capacidades(config)
