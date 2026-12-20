from typing import Literal

from pydantic import BaseModel, Field, SecretStr, field_validator, model_validator

PresetProveedor = Literal["openai", "custom"]
ClaveOrigen = Literal["cliente", "servidor"]


class ModelosProveedor(BaseModel):
    chat: str = Field(min_length=1, max_length=120)
    stt: str = Field(min_length=1, max_length=120)
    tts: str = Field(min_length=1, max_length=120)
    embeddings: str = Field(min_length=1, max_length=120)


class VocesProveedor(BaseModel):
    es: str = Field(min_length=1, max_length=60)
    en: str = Field(min_length=1, max_length=60)


class ProveedorConfig(BaseModel):
    """Configuración de Proveedor y Clave que aporta el Usuario (BYOK). La Clave es un secreto."""

    preset: PresetProveedor = "openai"
    base_url: str | None = Field(default=None, max_length=500)
    api_key: SecretStr
    modelos: ModelosProveedor
    voces: VocesProveedor
    usar_busqueda_web_nativa: bool = True

    @field_validator("api_key")
    @classmethod
    def _api_key_no_vacia(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("La Clave no puede estar vacía")
        return value

    @field_validator("base_url")
    @classmethod
    def _base_url_valida(cls, value: str | None) -> str | None:
        if value is None:
            return None
        limpio = value.strip().rstrip("/")
        if not limpio.startswith(("http://", "https://")):
            raise ValueError("La URL base debe empezar por http:// o https://")
        return limpio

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


class ValidacionProveedorOut(BaseModel):
    valida: bool
    capacidades: CapacidadesProveedor


class ProveedorDefaultsOut(BaseModel):
    clave_origen: ClaveOrigen
    preset: PresetProveedor
    base_url: str
    modelos: ModelosProveedor
    voces: VocesProveedor
    usar_busqueda_web_nativa: bool
