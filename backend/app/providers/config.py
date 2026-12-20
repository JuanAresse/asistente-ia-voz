from typing import Literal

from pydantic import BaseModel, Field, SecretStr, field_validator, model_validator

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
    return limpio


class ModelosProveedor(BaseModel):
    chat: str = Field(min_length=1, max_length=120)
    stt: str = Field(min_length=1, max_length=120)
    tts: str = Field(min_length=1, max_length=120)
    embeddings: str = Field(min_length=1, max_length=120)


class VocesProveedor(BaseModel):
    es: str = Field(min_length=1, max_length=60)
    en: str = Field(min_length=1, max_length=60)


class DeclaracionCapacidades(BaseModel):
    """Capacidades que el Usuario declara para un Proveedor personalizado (por defecto, ninguna)."""

    stt: bool = False
    tts: bool = False
    embeddings: bool = False


class ProveedorConfig(BaseModel):
    """Configuración de Proveedor y Clave que aporta el Usuario (BYOK). La Clave es un secreto."""

    preset: PresetProveedor = "openai"
    base_url: str | None = Field(default=None, max_length=500)
    clave: SecretStr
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
