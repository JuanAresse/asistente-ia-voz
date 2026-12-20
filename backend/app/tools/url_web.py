"""Validación pura de URLs para la Acción de navegador."""

from urllib.parse import urlsplit

ESQUEMAS_WEB_PERMITIDOS = frozenset({"http", "https"})


class UrlWebInvalida(ValueError):
    """La URL no es segura o no es una URL web http(s) válida."""


def validar_url_web(valor: str) -> str:
    """Devuelve la URL http(s) validada o lanza `UrlWebInvalida`."""
    if not isinstance(valor, str):
        raise UrlWebInvalida("La URL debe ser texto")
    url = valor.strip()
    if not url:
        raise UrlWebInvalida("La URL está vacía")
    if any(
        caracter.isspace() or ord(caracter) < 32 or ord(caracter) == 127 or caracter == "\\"
        for caracter in url
    ):
        raise UrlWebInvalida("La URL contiene espacios o caracteres no permitidos")
    try:
        partes = urlsplit(url)
        _ = partes.port
    except ValueError as exc:
        raise UrlWebInvalida("La URL no es válida") from exc
    if partes.scheme.lower() not in ESQUEMAS_WEB_PERMITIDOS:
        raise UrlWebInvalida("Solo se permiten URLs http o https")
    if not partes.hostname:
        raise UrlWebInvalida("La URL no tiene un host válido")
    if partes.username is not None or partes.password is not None:
        raise UrlWebInvalida("La URL no puede incluir credenciales")
    return url
