export const CLAVES_NOMBRE_HERRAMIENTA: Record<string, string> = {
  hora_fecha: "tools.names.hora_fecha",
  clima: "tools.names.clima",
  abrir_web: "tools.names.abrir_web",
  recuerdo: "tools.names.recuerdo",
  notas: "tools.names.notas",
  listas: "tools.names.listas",
  temporizador: "tools.names.temporizador",
  recordatorio: "tools.names.recordatorio",
};

export function esUrlWebSegura(url: string): boolean {
  try {
    const parseada = new URL(url);
    return parseada.protocol === "http:" || parseada.protocol === "https:";
  } catch {
    return false;
  }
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
