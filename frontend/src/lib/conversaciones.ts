import { pedirConPerfil } from "./api";
import type { FuenteWeb } from "./herramientas";

export type HerramientaTurno = {
  nombre: string;
  ok: boolean;
  error?: string;
  fuentes?: FuenteWeb[];
};

export type Turno = {
  id: string;
  orden: number;
  texto_usuario: string;
  texto_asistente: string;
  estado: string;
  herramientas: HerramientaTurno[];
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

function pedir(ruta: string, perfilId: string, init?: RequestInit): Promise<Response> {
  return pedirConPerfil(ruta, perfilId, init, "La petición de Conversaciones falló");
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
