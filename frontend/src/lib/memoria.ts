import { pedirConPerfil, type Perfil } from "./api";
import type { Aviso } from "./avisos";
import type { ConversacionDetalle } from "./conversaciones";
import type { Lista, Nota } from "./notasListas";
import type { ProveedorConfig } from "./proveedor";

export type Recuerdo = {
  id: string;
  perfil_id: string;
  contenido: string;
  critico: boolean;
  origen_turno_id: string | null;
  creado_en: string;
  actualizado_en: string;
};

export type ExportacionMemoria = {
  perfil: Perfil;
  exportado_en: string;
  conversaciones: ConversacionDetalle[];
  recuerdos: Recuerdo[];
  notas: Nota[];
  listas: Lista[];
  avisos: Aviso[];
};

export async function listarRecuerdos(
  perfilId: string,
  signal?: AbortSignal,
): Promise<Recuerdo[]> {
  const response = await pedirConPerfil(
    "/api/memories",
    perfilId,
    { signal },
    "La petición de Recuerdos falló",
  );
  return (await response.json()) as Recuerdo[];
}

export async function actualizarRecuerdo(
  perfilId: string,
  recuerdoId: string,
  contenido: string,
  proveedor: ProveedorConfig | null,
): Promise<Recuerdo> {
  const cuerpo: Record<string, unknown> = { contenido };
  if (proveedor !== null) {
    cuerpo.proveedor = proveedor;
  }
  const response = await pedirConPerfil(
    `/api/memories/${recuerdoId}`,
    perfilId,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cuerpo),
    },
    "No se pudo actualizar el Recuerdo",
  );
  return (await response.json()) as Recuerdo;
}

export async function borrarRecuerdo(perfilId: string, recuerdoId: string): Promise<void> {
  await pedirConPerfil(
    `/api/memories/${recuerdoId}`,
    perfilId,
    { method: "DELETE" },
    "No se pudo borrar el Recuerdo",
  );
}

export async function exportarMemoria(
  perfilId: string,
  signal?: AbortSignal,
): Promise<ExportacionMemoria> {
  const response = await pedirConPerfil(
    "/api/profile/export",
    perfilId,
    { signal },
    "No se pudo exportar la Memoria",
  );
  return (await response.json()) as ExportacionMemoria;
}

export async function borrarMemoria(perfilId: string): Promise<void> {
  await pedirConPerfil(
    "/api/profile/memory",
    perfilId,
    { method: "DELETE" },
    "No se pudo borrar la Memoria",
  );
}
