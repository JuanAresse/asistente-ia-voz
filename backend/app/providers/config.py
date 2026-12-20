from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

PresetProveedor = Literal["openai", "custom"]
ClaveOrigen = Literal["cliente", "servidor"]
CodigoErrorProveedor = Literal[
    "clave_invalida",
    "sin_saldo",
    "limite_velocidad",
    "proveedor_no_disponible",
    "tiempo_agotado",
    "peticion_invalida",
]


def normalizar_base_url(valor: str) -> str:
    limpio = valor.strip().rstrip("/")
    if not limpio.startswith(("http://", "https://")):
        raise ValueError("La URL base debe empezar por http:// o https://")
    if any(caracter.isspace() for caracter in limpio):
        raise ValueError("La URL base no puede contener espacios")
    partes = urlsplit(limpio)
    if partes.scheme not in {"http", "https"} or not partes.netloc:
        raise ValueError("La URL base debe incluir esquema y host")
    return limpio


class _ModeloEstricto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ModelosProveedor(_ModeloEstricto):
    chat: str = Field(min_length=1, max_length=120)
    stt: str = Field(min_length=1, max_length=120)
    tts: str = Field(min_length=1, max_length=120)
    embeddings: str = Field(min_length=1, max_length=120)

    @field_validator("chat", "stt", "tts", "embeddings")
    @classmethod
    def _modelo_no_vacio(cls, value: str) -> str:
        limpio = value.strip()
        if not limpio:
            raise ValueError("El nombre del modelo no puede estar vacío")
        return limpio


class VocesProveedor(_ModeloEstricto):
    es: str = Field(min_length=1, max_length=60)
    en: str = Field(min_length=1, max_length=60)

    @field_validator("es", "en")
    @classmethod
    def _voz_no_vacia(cls, value: str) -> str:
        limpio = value.strip()
        if not limpio:
            raise ValueError("La voz no puede estar vacía")
        return limpio


class DeclaracionCapacidades(_ModeloEstricto):
    """Capacidades que el Usuario declara para un Proveedor personalizado (por defecto, ninguna)."""

    stt: bool = False
    tts: bool = False
    embeddings: bool = False


class ProveedorConfig(_ModeloEstricto):
    """Configuración de Proveedor y Clave que aporta el Usuario (BYOK). La Clave es un secreto."""

    preset: PresetProveedor = "openai"
    base_url: str | None = Field(default=None, max_length=500)
    clave: SecretStr = Field(min_length=1, max_length=4096)
    modelos: ModelosProveedor
    voces: VocesProveedor
    usar_busqueda_web_nativa: bool = True
    capacidades_declaradas: DeclaracionCapacidades = Field(default_factory=DeclaracionCapacidades)

    @field_validator("clave")
    @classmethod
    def _clave_no_vacia(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("La Clave no puede estar vacía")
        return value

    @field_validator("base_url")
    @classmethod
    def _base_url_valida(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return normalizar_base_url(value)

    @model_validator(mode="after")
    def _base_url_obligatoria_para_personalizado(self) -> "ProveedorConfig":
        if self.preset == "custom" and not self.base_url:
            raise ValueError("Un Proveedor personalizado necesita base_url")
        return self


class CapacidadesProveedor(BaseModel):
    chat: bool
    stt: bool
    tts: bool
    embeddings: bool
    busqueda_web_nativa: bool
