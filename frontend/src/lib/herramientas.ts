export type FuenteWeb = {
  titulo: string;
  url: string;
};

export const CLAVES_NOMBRE_HERRAMIENTA: Record<string, string> = {
  hora_fecha: "tools.names.hora_fecha",
  clima: "tools.names.clima",
  abrir_web: "tools.names.abrir_web",
  recuerdo: "tools.names.recuerdo",
  notas: "tools.names.notas",
  listas: "tools.names.listas",
  temporizador: "tools.names.temporizador",
  recordatorio: "tools.names.recordatorio",
  buscar_web: "tools.names.buscar_web",
};

export function esUrlWebSegura(url: string): boolean {
  try {
    const parseada = new URL(url);
    return parseada.protocol === "http:" || parseada.protocol === "https:";
  } catch {
    return false;
  }
}

/** Normaliza y filtra fuentes citadas recibidas del backend. */
export function leerFuentesWeb(valor: unknown): FuenteWeb[] {
  if (!Array.isArray(valor)) {
    return [];
  }
  const vistas = new Set<string>();
  const fuentes: FuenteWeb[] = [];
  for (const elemento of valor as unknown[]) {
    if (typeof elemento !== "object" || elemento === null) {
      continue;
    }
    const datos = elemento as Record<string, unknown>;
    const url = typeof datos.url === "string" ? datos.url.trim() : "";
    if (url === "" || vistas.has(url) || !esUrlWebSegura(url)) {
      continue;
    }
    const titulo = typeof datos.titulo === "string" ? datos.titulo.trim() : "";
    vistas.add(url);
    fuentes.push({ titulo: titulo === "" ? url : titulo, url });
  }
  return fuentes;
}

/** Intenta abrir la URL en una pestaña nueva; devuelve false si el navegador la bloquea. */
export function abrirEnPestanaNueva(url: string): boolean {
  if (!esUrlWebSegura(url)) {
    return false;
  }
  try {
    const ventana = window.open(url, "_blank", "noopener,noreferrer");
    return ventana !== null;
  } catch {
    return false;
  }
}
