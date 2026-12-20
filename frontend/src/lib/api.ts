import { urlApi } from "./config";

export type Perfil = {
  id: string;
  idioma_preferido: string;
  creado_en: string;
};

export class ApiError extends Error {
  readonly code: string;
  readonly retryAfter: number | null;

  constructor(code: string, message: string, retryAfter: number | null = null) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.retryAfter = retryAfter;
  }
}

type ErrorBody = { error?: { code?: string; message?: string; retry_after?: number } };

export type DetalleError = { code: string; retryAfter: number | null };

export async function leerErrorRespuesta(response: Response): Promise<DetalleError> {
  try {
    const body = (await response.json()) as ErrorBody;
    const retryAfter =
      typeof body.error?.retry_after === "number" ? body.error.retry_after : null;
    return { code: body.error?.code ?? "error_desconocido", retryAfter };
  } catch {
    return { code: "error_desconocido", retryAfter: null };
  }
}

export async function leerCodigoError(response: Response): Promise<string> {
  return (await leerErrorRespuesta(response)).code;
}

/** Petición JSON autenticada por el Perfil (cabecera X-Vox-Profile). */
export async function pedirConPerfil(
  ruta: string,
  perfilId: string,
  init: RequestInit = {},
  mensajeError = "La petición al servidor falló",
): Promise<Response> {
  const headers = new Headers(init.headers);
  if (!headers.has("Accept")) {
    headers.set("Accept", "application/json");
  }
  headers.set("X-Vox-Profile", perfilId);
  let response: Response;
  try {
    response = await fetch(urlApi(ruta), { ...init, headers });
  } catch {
    throw new ApiError("proveedor_no_disponible", "No se pudo conectar con el servidor");
  }
  if (!response.ok) {
    const detalle = await leerErrorRespuesta(response);
    throw new ApiError(detalle.code, mensajeError, detalle.retryAfter);
  }
  return response;
}

export async function obtenerPerfil(perfilId: string, signal?: AbortSignal): Promise<Perfil> {
  const response = await pedirConPerfil("/api/profile", perfilId, { signal });
  return (await response.json()) as Perfil;
}

export async function actualizarPerfil(
  perfilId: string,
  idiomaPreferido: "es" | "en",
  signal?: AbortSignal,
): Promise<Perfil> {
  const response = await pedirConPerfil(
    "/api/profile",
    perfilId,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ idioma_preferido: idiomaPreferido }),
      signal,
    },
    "No se pudo actualizar el Perfil",
  );
  return (await response.json()) as Perfil;
}
