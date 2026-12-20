import { ApiError, leerErrorRespuesta } from "./api";
import { urlApi } from "./config";

export type PresetProveedor = "openai" | "custom";
export type ClaveOrigen = "cliente" | "servidor";
export type CodigoErrorProveedor =
  | "clave_invalida"
  | "sin_saldo"
  | "limite_velocidad"
  | "proveedor_no_disponible"
  | "tiempo_agotado"
  | "peticion_invalida";

export const CODIGOS_ERROR_PROVEEDOR: readonly CodigoErrorProveedor[] = [
  "clave_invalida",
  "sin_saldo",
  "limite_velocidad",
  "proveedor_no_disponible",
  "tiempo_agotado",
  "peticion_invalida",
];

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

export type DeclaracionCapacidades = {
  stt: boolean;
  tts: boolean;
  embeddings: boolean;
};

export type ProveedorConfig = {
  preset: PresetProveedor;
  base_url: string | null;
  clave: string;
  modelos: ModelosProveedor;
  voces: VocesProveedor;
  usar_busqueda_web_nativa: boolean;
  capacidades_declaradas: DeclaracionCapacidades;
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

export type EntradaFormulario = {
  preset: PresetProveedor;
  baseUrlCustom: string;
  clave: string;
  modelos: ModelosProveedor;
  voces: VocesProveedor;
  busquedaNativa: boolean;
  capacidadesDeclaradas: DeclaracionCapacidades;
};

export function construirConfig(entrada: EntradaFormulario): ProveedorConfig {
  const esPersonalizado = entrada.preset === "custom";
  return {
    preset: entrada.preset,
    base_url: esPersonalizado ? entrada.baseUrlCustom.trim() : null,
    clave: entrada.clave.trim(),
    modelos: {
      chat: entrada.modelos.chat.trim(),
      stt: entrada.modelos.stt.trim(),
      tts: entrada.modelos.tts.trim(),
      embeddings: entrada.modelos.embeddings.trim(),
    },
    voces: { es: entrada.voces.es.trim(), en: entrada.voces.en.trim() },
    usar_busqueda_web_nativa: entrada.preset === "openai" ? entrada.busquedaNativa : false,
    capacidades_declaradas: esPersonalizado
      ? entrada.capacidadesDeclaradas
      : { stt: false, tts: false, embeddings: false },
  };
}

export type ProveedorEfectivo = {
  preset: PresetProveedor;
  modeloChat: string;
  claveOrigen: ClaveOrigen;
};

export function proveedorEfectivo(
  defaults: ProveedorDefaults,
  config: ProveedorConfig | null,
): ProveedorEfectivo {
  if (defaults.clave_origen === "servidor" || config === null) {
    return {
      preset: defaults.preset,
      modeloChat: defaults.modelos.chat,
      claveOrigen: defaults.clave_origen,
    };
  }
  return { preset: config.preset, modeloChat: config.modelos.chat, claveOrigen: "cliente" };
}

export function capacidadesDeServidor(defaults: ProveedorDefaults): CapacidadesProveedor {
  return {
    chat: true,
    stt: true,
    tts: true,
    embeddings: true,
    busqueda_web_nativa: defaults.usar_busqueda_web_nativa,
  };
}

async function pedirJson<T>(url: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  headers.set("Accept", "application/json");
  let response: Response;
  try {
    response = await fetch(url, { ...init, headers });
  } catch {
    throw new ApiError("proveedor_no_disponible", "No se pudo conectar con el servidor");
  }
  if (!response.ok) {
    const detalle = await leerErrorRespuesta(response);
    throw new ApiError(detalle.code, "La petición al servidor falló", detalle.retryAfter);
  }
  return (await response.json()) as T;
}

export function obtenerDefaultsProveedor(signal?: AbortSignal): Promise<ProveedorDefaults> {
  return pedirJson<ProveedorDefaults>(urlApi("/api/provider/defaults"), { signal });
}

export function validarProveedor(config: ProveedorConfig): Promise<ValidacionProveedor> {
  return pedirJson<ValidacionProveedor>(urlApi("/api/provider/validate"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(config),
  });
}
