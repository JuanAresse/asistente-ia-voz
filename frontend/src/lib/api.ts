export type Perfil = {
  id: string;
  idioma_preferido: string;
  creado_en: string;
};

export class ApiError extends Error {
  readonly code: string;

  constructor(code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.code = code;
  }
}

type ErrorBody = { error?: { code?: string; message?: string } };

export async function leerCodigoError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as ErrorBody;
    return body.error?.code ?? "error_desconocido";
  } catch {
    return "error_desconocido";
  }
}

import { urlApi } from "./config";

export async function obtenerPerfil(perfilId: string, signal?: AbortSignal): Promise<Perfil> {
  const response = await fetch(urlApi("/api/profile"), {
    headers: { Accept: "application/json", "X-Vox-Profile": perfilId },
    signal,
  });
  if (!response.ok) {
    throw new ApiError(await leerCodigoError(response), "No se pudo cargar el Perfil");
  }
  return (await response.json()) as Perfil;
}
