import { pedirConPerfil } from "./api";

export type Nota = {
  id: string;
  perfil_id: string;
  contenido: string;
  creado_en: string;
  actualizado_en: string;
};

export type ElementoLista = {
  id: string;
  lista_id: string;
  texto: string;
  hecho: boolean;
  posicion: number;
};

export type Lista = {
  id: string;
  perfil_id: string;
  nombre: string;
  creada_en: string;
  elementos: ElementoLista[];
};

async function pedirJson<T>(
  ruta: string,
  perfilId: string,
  init: RequestInit,
  mensajeError: string,
): Promise<T> {
  const response = await pedirConPerfil(ruta, perfilId, init, mensajeError);
  return (await response.json()) as T;
}

export async function listarNotas(perfilId: string, signal?: AbortSignal): Promise<Nota[]> {
  const response = await pedirConPerfil(
    "/api/notes",
    perfilId,
    { signal },
    "La petición de Notas falló",
  );
  return (await response.json()) as Nota[];
}

export async function crearNota(perfilId: string, contenido: string): Promise<Nota> {
  return pedirJson<Nota>(
    "/api/notes",
    perfilId,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ contenido }),
    },
    "No se pudo crear la Nota",
  );
}

export async function actualizarNota(
  perfilId: string,
  notaId: string,
  contenido: string,
): Promise<Nota> {
  return pedirJson<Nota>(
    `/api/notes/${notaId}`,
    perfilId,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ contenido }),
    },
    "No se pudo actualizar la Nota",
  );
}

export async function borrarNota(perfilId: string, notaId: string): Promise<void> {
  await pedirConPerfil(
    `/api/notes/${notaId}`,
    perfilId,
    { method: "DELETE" },
    "No se pudo borrar la Nota",
  );
}

export async function listarListas(perfilId: string, signal?: AbortSignal): Promise<Lista[]> {
  const response = await pedirConPerfil(
    "/api/lists",
    perfilId,
    { signal },
    "La petición de Listas falló",
  );
  return (await response.json()) as Lista[];
}

export async function crearLista(perfilId: string, nombre: string): Promise<Lista> {
  return pedirJson<Lista>(
    "/api/lists",
    perfilId,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ nombre }),
    },
    "No se pudo crear la Lista",
  );
}

export async function renombrarLista(
  perfilId: string,
  listaId: string,
  nombre: string,
): Promise<Lista> {
  return pedirJson<Lista>(
    `/api/lists/${listaId}`,
    perfilId,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ nombre }),
    },
    "No se pudo actualizar la Lista",
  );
}

export async function borrarLista(perfilId: string, listaId: string): Promise<void> {
  await pedirConPerfil(
    `/api/lists/${listaId}`,
    perfilId,
    { method: "DELETE" },
    "No se pudo borrar la Lista",
  );
}

export async function anadirElemento(
  perfilId: string,
  listaId: string,
  texto: string,
): Promise<ElementoLista> {
  return pedirJson<ElementoLista>(
    `/api/lists/${listaId}/items`,
    perfilId,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ texto }),
    },
    "No se pudo añadir el elemento",
  );
}

export async function actualizarElemento(
  perfilId: string,
  listaId: string,
  elementoId: string,
  cambios: { texto?: string; hecho?: boolean },
): Promise<ElementoLista> {
  return pedirJson<ElementoLista>(
    `/api/lists/${listaId}/items/${elementoId}`,
    perfilId,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cambios),
    },
    "No se pudo actualizar el elemento",
  );
}

export async function borrarElemento(
  perfilId: string,
  listaId: string,
  elementoId: string,
): Promise<void> {
  await pedirConPerfil(
    `/api/lists/${listaId}/items/${elementoId}`,
    perfilId,
    { method: "DELETE" },
    "No se pudo borrar el elemento",
  );
}
