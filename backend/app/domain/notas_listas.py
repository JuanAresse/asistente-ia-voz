"""Reglas puras de Notas y Listas: limpieza, normalización y búsqueda."""

from __future__ import annotations

import unicodedata


class NotaNoEncontrada(Exception):
    """La Nota solicitada no existe en el Perfil."""


class ListaNoEncontrada(Exception):
    """La Lista solicitada no existe en el Perfil."""


class ListaDuplicada(Exception):
    """Ya existe una Lista con ese nombre normalizado en el Perfil."""


class ElementoNoEncontrado(Exception):
    """El elemento solicitado no existe en la Lista."""


def limpiar_texto(texto: str) -> str:
    """Normaliza espacios visibles de una Nota, Lista o elemento."""
    return " ".join(texto.split())


def normalizar_texto(texto: str) -> str:
    """Normaliza para comparar: sin acentos, minúsculas y espacios simples."""
    descompuesto = unicodedata.normalize("NFKD", texto)
    sin_acentos = "".join(
        caracter for caracter in descompuesto if not unicodedata.combining(caracter)
    )
    caracteres = [caracter if caracter.isalnum() else " " for caracter in sin_acentos.casefold()]
    return " ".join("".join(caracteres).split())


def normalizar_nombre_lista(nombre: str) -> str:
    """Clave de unicidad de una Lista por Perfil, sin distinguir mayúsculas."""
    return normalizar_texto(limpiar_texto(nombre))


def texto_coincide(contenido: str, consulta: str) -> bool:
    """Coincidencia de búsqueda tolerante a mayúsculas, acentos y signos."""
    normalizado_contenido = normalizar_texto(contenido)
    normalizada_consulta = normalizar_texto(consulta)
    if not normalizado_contenido or not normalizada_consulta:
        return False
    return normalizada_consulta in normalizado_contenido
