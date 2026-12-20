import { ApiError, leerCodigoError } from "./api";

export type PresetProveedor = "openai" | "custom";
export type ClaveOrigen = "cliente" | "servidor";

export type ModelosProveedor = {
  chat: string;
  stt: string;
  tts: string;
  embeddings: string;
};

export type VocesProveedor = {
  es: string;
  en: string;
};

export type ProveedorConfig = {
  preset: PresetProveedor;
  base_url: string | null;
  api_key: string;
  modelos: ModelosProveedor;
  voces: VocesProveedor;
  usar_busqueda_web_nativa: boolean;
};

export type CapacidadesProveedor = {
  chat: boolean;
  stt: boolean;
  tts: boolean;
  embeddings: boolean;
  busqueda_web_nativa: boolean;
};

export type ValidacionProveedor = {
  valida: boolean;
  capacidades: CapacidadesProveedor;
};

export type ProveedorDefaults = {
  clave_origen: ClaveOrigen;
  preset: PresetProveedor;
  base_url: string;
  modelos: ModelosProveedor;
  voces: VocesProveedor;
  usar_busqueda_web_nativa: boolean;
};

export async function obtenerDefaultsProveedor(
  signal?: AbortSignal,
): Promise<ProveedorDefaults> {
  let response: Response;
  try {
    response = await fetch("/api/provider/defaults", {
      headers: { Accept: "application/json" },
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiError("proveedor_no_disponible", "No se pudo conectar con el servidor");
  }
  if (!response.ok) {
    throw new ApiError(await leerCodigoError(response), "No se pudo cargar la configuración");
  }
  return (await response.json()) as ProveedorDefaults;
}

export async function validarProveedor(
  config: ProveedorConfig,
  signal?: AbortSignal,
): Promise<ValidacionProveedor> {
  let response: Response;
  try {
    response = await fetch("/api/provider/validate", {
      method: "POST",
      headers: { Accept: "application/json", "Content-Type": "application/json" },
      body: JSON.stringify(config),
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiError("proveedor_no_disponible", "No se pudo conectar con el servidor");
  }
  if (!response.ok) {
    throw new ApiError(await leerCodigoError(response), "El Proveedor rechazó la configuración");
  }
  return (await response.json()) as ValidacionProveedor;
}
