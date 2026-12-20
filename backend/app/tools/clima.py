"""Herramienta `clima`: geocodificación y tiempo actual con Open-Meteo."""

from dataclasses import dataclass
from typing import Any, cast

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.tools.registro import ContextoHerramientas, Herramienta, ResultadoHerramienta

OPEN_METEO_TIMEOUT_SECONDS = 5.0

CODIGOS_TIEMPO_ES: dict[int, str] = {
    0: "Despejado",
    1: "Mayormente despejado",
    2: "Parcialmente nublado",
    3: "Nublado",
    45: "Niebla",
    48: "Niebla helada",
    51: "Llovizna ligera",
    53: "Llovizna moderada",
    55: "Llovizna intensa",
    56: "Llovizna helada ligera",
    57: "Llovizna helada intensa",
    61: "Lluvia ligera",
    63: "Lluvia moderada",
    65: "Lluvia intensa",
    66: "Lluvia helada ligera",
    67: "Lluvia helada intensa",
    71: "Nieve ligera",
    73: "Nieve moderada",
    75: "Nieve intensa",
    77: "Granos de nieve",
    80: "Chubascos ligeros",
    81: "Chubascos moderados",
    82: "Chubascos intensos",
    85: "Chubascos de nieve ligeros",
    86: "Chubascos de nieve intensos",
    95: "Tormenta",
    96: "Tormenta con granizo ligero",
    99: "Tormenta con granizo intenso",
}

CODIGOS_TIEMPO_EN: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


class ErrorClima(Exception):
    """Fallo tipificado del cliente Open-Meteo."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Lugar:
    nombre: str
    pais: str | None
    region: str | None
    latitud: float
    longitud: float
    zona_horaria: str | None


@dataclass(frozen=True)
class ClimaActual:
    temperatura_c: float
    sensacion_c: float | None
    viento_kmh: float | None
    codigo_tiempo: int
    actualizado_en: str | None


class ClienteOpenMeteo:
    """Adaptador HTTP de Open-Meteo (geocodificación + previsión actual)."""

    def __init__(
        self,
        *,
        geocoding_url: str,
        forecast_url: str,
        timeout_seconds: float = OPEN_METEO_TIMEOUT_SECONDS,
    ) -> None:
        self._geocoding_url = geocoding_url
        self._forecast_url = forecast_url
        self._timeout = timeout_seconds

    async def _get_json(self, url: str, params: dict[str, str | int | float]) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=self._timeout, trust_env=False) as client:
                respuesta = await client.get(url, params=params)
        except httpx.HTTPError as exc:
            raise ErrorClima(
                "servicio_no_disponible", "No se pudo conectar con el servicio de clima"
            ) from exc
        if respuesta.status_code != 200:
            raise ErrorClima("servicio_no_disponible", "El servicio de clima no está disponible")
        try:
            datos: object = respuesta.json()
        except ValueError as exc:
            raise ErrorClima(
                "respuesta_invalida", "El servicio de clima devolvió una respuesta no válida"
            ) from exc
        if not isinstance(datos, dict):
            raise ErrorClima(
                "respuesta_invalida", "El servicio de clima devolvió una respuesta no válida"
            )
        return cast(dict[str, Any], datos)

    async def geocodificar(self, ciudad: str, idioma: str) -> Lugar | None:
        datos = await self._get_json(
            self._geocoding_url,
            {
                "name": ciudad,
                "count": 1,
                "language": "es" if idioma == "es" else "en",
                "format": "json",
            },
        )
        resultados = datos.get("results")
        if not resultados:
            return None
        if not isinstance(resultados, list) or not isinstance(resultados[0], dict):
            raise ErrorClima(
                "respuesta_invalida", "El servicio de clima devolvió una respuesta no válida"
            )
        primero: dict[str, Any] = resultados[0]
        try:
            latitud = float(primero["latitude"])
            longitud = float(primero["longitude"])
            nombre = str(primero["name"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ErrorClima(
                "respuesta_invalida", "El servicio de clima devolvió una respuesta no válida"
            ) from exc
        return Lugar(
            nombre=nombre,
            pais=str(primero["country"]) if primero.get("country") is not None else None,
            region=str(primero["admin1"]) if primero.get("admin1") is not None else None,
            latitud=latitud,
            longitud=longitud,
            zona_horaria=(
                str(primero["timezone"]) if primero.get("timezone") is not None else None
            ),
        )

    async def clima_actual(self, lugar: Lugar) -> ClimaActual:
        datos = await self._get_json(
            self._forecast_url,
            {
                "latitude": lugar.latitud,
                "longitude": lugar.longitud,
                "current": ("temperature_2m,apparent_temperature,weather_code,wind_speed_10m"),
                "timezone": "auto",
            },
        )
        actual = datos.get("current")
        if not isinstance(actual, dict):
            raise ErrorClima(
                "respuesta_invalida", "El servicio de clima devolvió una respuesta no válida"
            )

        def numero(campo: str) -> float:
            valor = actual.get(campo)
            if isinstance(valor, bool) or not isinstance(valor, int | float):
                raise ErrorClima(
                    "respuesta_invalida",
                    "El servicio de clima devolvió una respuesta no válida",
                )
            return float(valor)

        temperatura = numero("temperature_2m")
        codigo = actual.get("weather_code")
        if isinstance(codigo, bool) or not isinstance(codigo, int):
            raise ErrorClima(
                "respuesta_invalida", "El servicio de clima devolvió una respuesta no válida"
            )
        sensacion_valor = actual.get("apparent_temperature")
        sensacion = (
            float(sensacion_valor)
            if not isinstance(sensacion_valor, bool) and isinstance(sensacion_valor, int | float)
            else None
        )
        viento_valor = actual.get("wind_speed_10m")
        viento = (
            float(viento_valor)
            if not isinstance(viento_valor, bool) and isinstance(viento_valor, int | float)
            else None
        )
        actualizado = actual.get("time")
        return ClimaActual(
            temperatura_c=temperatura,
            sensacion_c=sensacion,
            viento_kmh=viento,
            codigo_tiempo=codigo,
            actualizado_en=str(actualizado) if actualizado is not None else None,
        )


class ArgsClima(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    ciudad: str = Field(min_length=1, max_length=100)

    @field_validator("ciudad")
    @classmethod
    def _no_vacia(cls, value: str) -> str:
        limpia = value.strip()
        if not limpia:
            raise ValueError("La ciudad no puede estar vacía")
        return limpia


def crear_herramienta_clima(*, geocoding_url: str, forecast_url: str) -> Herramienta:
    cliente = ClienteOpenMeteo(geocoding_url=geocoding_url, forecast_url=forecast_url)

    async def ejecutar(contexto: ContextoHerramientas, argumentos: Any) -> ResultadoHerramienta:
        args = cast(ArgsClima, argumentos)
        try:
            lugar = await cliente.geocodificar(ciudad=args.ciudad, idioma=contexto.idioma)
            if lugar is None:
                return ResultadoHerramienta.fallo(
                    "ciudad_no_encontrada",
                    f"No se encontró la ciudad '{args.ciudad}'",
                )
            actual = await cliente.clima_actual(lugar)
        except ErrorClima as exc:
            return ResultadoHerramienta.fallo(exc.code, exc.message)
        codigos = CODIGOS_TIEMPO_EN if contexto.idioma == "en" else CODIGOS_TIEMPO_ES
        estado = codigos.get(
            actual.codigo_tiempo, "Desconocido" if contexto.idioma == "es" else "Unknown"
        )
        datos = {
            "ciudad": lugar.nombre,
            "pais": lugar.pais,
            "region": lugar.region,
            "zona_horaria": lugar.zona_horaria,
            "temperatura_c": actual.temperatura_c,
            "sensacion_c": actual.sensacion_c,
            "estado": estado,
            "codigo_tiempo": actual.codigo_tiempo,
            "viento_kmh": actual.viento_kmh,
            "actualizado_en": actual.actualizado_en,
        }
        return ResultadoHerramienta.exito(datos)

    return Herramienta(
        nombre="clima",
        descripcion=(
            "Consulta el tiempo actual de una ciudad con Open-Meteo. Devuelve temperatura, "
            "sensación térmica, estado del cielo, viento y la ciudad resuelta. "
            "Parámetro: ciudad (nombre de la ciudad)."
        ),
        modelo_argumentos=ArgsClima,
        ejecutar=ejecutar,
    )
