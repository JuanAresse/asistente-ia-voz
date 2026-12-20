import { ApiError, leerCodigoError } from "./api";
import { urlApi } from "./config";

export type Turno = {
  id: string;
  orden: number;
  texto_usuario: string;
  texto_asistente: string;
  estado: string;
  herramientas: Record<string, unknown>[];
  creado_en: string;
};

export type ConversacionResumen = {
  id: string;
  titulo: string;
  idioma: string;
  creada_en: string;
  actualizada_en: string;
};

export type ConversacionDetalle = ConversacionResumen & { turnos: Turno[] };

async function pedir(ruta: string, perfilId: string, init?: RequestInit): Promise<Response> {
  const headers = new Headers(init?.headers);
  headers.set("Accept", "application/json");
  headers.set("X-Vox-Profile", perfilId);
  let response: Response;
  try {
    response = await fetch(urlApi(ruta), { ...init, headers });
  } catch {
    throw new ApiError("proveedor_no_disponible", "No se pudo conectar con el servidor");
  }
  if (!response.ok) {
    throw new ApiError(await leerCodigoError(response), "La petición de Conversaciones falló");
  }
  return response;
}

export async function listarConversaciones(
  perfilId: string,
  signal?: AbortSignal,
): Promise<ConversacionResumen[]> {
  const response = await pedir("/api/conversations", perfilId, { signal });
  return (await response.json()) as ConversacionResumen[];
}

export async function obtenerConversacion(
  perfilId: string,
  conversacionId: string,
  signal?: AbortSignal,
): Promise<ConversacionDetalle> {
  const response = await pedir(`/api/conversations/${conversacionId}`, perfilId, { signal });
  return (await response.json()) as ConversacionDetalle;
}

export async function borrarConversacion(perfilId: string, conversacionId: string): Promise<void> {
  await pedir(`/api/conversations/${conversacionId}`, perfilId, { method: "DELETE" });
}
