import { pedirConPerfil } from "./api";

export type TipoAviso = "temporizador" | "recordatorio";
export type EstadoAviso = "pendiente" | "entregado" | "cancelado";

export type Aviso = {
  id: string;
  perfil_id: string;
  tipo: TipoAviso;
  texto: string;
  due_at: string;
  estado: EstadoAviso;
  entregado_en: string | null;
  creado_en: string;
};

export type AvisoEntrante = {
  id: string;
  tipo: TipoAviso;
  texto: string;
  audio: ArrayBuffer | null;
  mime: string | null;
};

export async function listarAvisos(perfilId: string, signal?: AbortSignal): Promise<Aviso[]> {
  const response = await pedirConPerfil(
    "/api/avisos",
    perfilId,
    { signal },
    "La petición de Avisos falló",
  );
  return (await response.json()) as Aviso[];
}

export async function crearAviso(
  perfilId: string,
  datos: { tipo: TipoAviso; texto: string; dueAt: string },
): Promise<Aviso> {
  const response = await pedirConPerfil(
    "/api/avisos",
    perfilId,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        tipo: datos.tipo,
        texto: datos.texto,
        due_at: datos.dueAt,
      }),
    },
    "No se pudo crear el Aviso",
  );
  return (await response.json()) as Aviso;
}

export async function cancelarAviso(perfilId: string, avisoId: string): Promise<Aviso> {
  const response = await pedirConPerfil(
    `/api/avisos/${avisoId}`,
    perfilId,
    { method: "DELETE" },
    "No se pudo cancelar el Aviso",
  );
  return (await response.json()) as Aviso;
}
