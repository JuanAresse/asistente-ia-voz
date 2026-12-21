from fastapi import APIRouter, Request

from app.config import Settings
from app.errors import ApiError
from app.providers.config import (
    CapacidadesProveedor,
    CodigoErrorProveedor,
    ModelosProveedor,
    ProveedorConfig,
    VocesProveedor,
)
from app.providers.openai_provider import ProveedorError, validar_proveedor
from app.schemas import ProveedorDefaultsOut, ValidacionProveedorOut

router = APIRouter(tags=["proveedor"])

MENSAJES_ERROR: dict[CodigoErrorProveedor, str] = {
    "clave_invalida": "La Clave no es válida o ha sido revocada",
    "sin_saldo": "El Proveedor rechazó la petición por falta de saldo",
    "limite_velocidad": (
        "El Proveedor limitó la velocidad de peticiones; inténtalo en unos segundos"
    ),
    "proveedor_no_disponible": "No se pudo conectar con el Proveedor",
    "tiempo_agotado": "El Proveedor tardó demasiado en responder",
    "peticion_invalida": "El Proveedor rechazó la petición; revisa el modelo y la URL base",
}


def defaults_de(settings: Settings) -> ProveedorDefaultsOut:
    return ProveedorDefaultsOut(
        clave_origen="servidor" if settings.clave_servidor else "cliente",
        preset="openai",
        base_url=settings.openai_base_url,
        modelos=ModelosProveedor(
            chat=settings.default_chat_model,
            stt=settings.default_stt_model,
            tts=settings.default_tts_model,
            embeddings=settings.default_embeddings_model,
        ),
        voces=VocesProveedor(es=settings.default_tts_voice_es, en=settings.default_tts_voice_en),
        usar_busqueda_web_nativa=settings.web_search_provider != "none",
    )


@router.get("/provider/defaults", response_model=ProveedorDefaultsOut)
async def provider_defaults(request: Request) -> ProveedorDefaultsOut:
    settings: Settings = request.app.state.settings
    return defaults_de(settings)


@router.post("/provider/validate", response_model=ValidacionProveedorOut)
async def provider_validate(config: ProveedorConfig, request: Request) -> ValidacionProveedorOut:
    settings: Settings = request.app.state.settings
    if settings.clave_servidor is not None:
        raise ApiError(
            403,
            "peticion_invalida",
            "El servidor usa su propia Clave y no admite validar otros Proveedores",
        )
    try:
        capacidades: CapacidadesProveedor = await validar_proveedor(
            config,
            base_url_por_defecto=settings.openai_base_url,
            timeout_seconds=settings.provider_timeout_seconds,
        )
    except ProveedorError as exc:
        mensaje = MENSAJES_ERROR[exc.code]
        if exc.code == "limite_velocidad" and exc.retry_after is not None:
            mensaje = (
                f"El Proveedor limitó la velocidad de peticiones; espera {exc.retry_after} segundos"
            )
        raise ApiError(400, exc.code, mensaje, retry_after=exc.retry_after) from exc
    return ValidacionProveedorOut(valida=True, capacidades=capacidades)
