"""Logs estructurados JSON de Vox: sin secretos ni texto completo de Conversaciones."""

import json
import logging
from contextvars import ContextVar, Token
from typing import Any

LOGGER_NAME = "vox"

_REQUEST_ID: ContextVar[str | None] = ContextVar("vox_request_id", default=None)

# Claves que nunca deben escribirse en un log, aunque alguien las pase por error.
_CLAVES_SENSIBLES = frozenset(
    {
        "clave",
        "api_key",
        "apikey",
        "authorization",
        "password",
        "secret",
        "secreto",
        "token",
    }
)
# Campos numéricos de uso de tokens de las métricas propias: no son credenciales y se
# conservan cuando su valor es numérico (o None); el resto de claves con "token" se redacta.
_CLAVES_USO_PERMITIDAS = frozenset({"entrada_tokens", "salida_tokens", "total_tokens"})
# Campos de contenido conversacional/audio: se sustituyen por metadatos, nunca por texto.
_CLAVES_CONTENIDO = frozenset(
    {
        "texto_usuario",
        "texto_asistente",
        "texto_conversacion",
        "contenido",
        "mensaje",
        "audio",
        "audio_b64",
    }
)


def configure_logging(level: str) -> logging.Logger:
    """Configura el logger de la aplicación para emitir una línea JSON por evento."""
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    logger.propagate = False
    return logger


def bind_request_id(value: str) -> Token[str | None]:
    return _REQUEST_ID.set(value)


def reset_request_id(token: Token[str | None]) -> None:
    _REQUEST_ID.reset(token)


def get_request_id() -> str | None:
    return _REQUEST_ID.get()


def _sanear(clave: str, valor: Any) -> Any:
    minuscula = clave.lower()
    if minuscula in _CLAVES_USO_PERMITIDAS and (
        valor is None or (isinstance(valor, (int, float)) and not isinstance(valor, bool))
    ):
        sensible = False
    else:
        sensible = (
            minuscula in _CLAVES_SENSIBLES
            or minuscula.endswith("_clave")
            or any(
                parte in minuscula
                for parte in (
                    "api_key",
                    "apikey",
                    "secret",
                    "secreto",
                    "token",
                    "authorization",
                    "password",
                )
            )
        )
    if sensible:
        return "***"
    if minuscula in _CLAVES_CONTENIDO:
        if isinstance(valor, str):
            return {"omitido": True, "longitud": len(valor)}
        return "***"
    if isinstance(valor, dict):
        return {str(k): _sanear(str(k), v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_sanear(clave, item) for item in valor]
    if isinstance(valor, (str, int, float, bool)) or valor is None:
        return valor
    return str(valor)


_NIVELES = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}


def log_event(
    event: str,
    *,
    level: str | int = logging.INFO,
    request_id: str | None = None,
    **campos: Any,
) -> None:
    """Emite una línea JSON con metadatos estructurados y saneados."""
    logger = logging.getLogger(LOGGER_NAME)
    datos: dict[str, Any] = {"event": event}
    actual = request_id or get_request_id()
    if actual is not None:
        datos["request_id"] = actual
    for clave, valor in campos.items():
        datos[clave] = _sanear(clave, valor)
    nivel = _NIVELES.get(level.upper(), logging.INFO) if isinstance(level, str) else level
    logger.log(nivel, json.dumps(datos, ensure_ascii=False, default=str))
