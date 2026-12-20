export function nombreArchivoMemoria(perfilId: string): string {
  return `vox-memoria-${perfilId.slice(0, 8)}.json`;
}

/** Descarga un objeto como archivo JSON legible en el navegador. */
export function descargarJson(nombre: string, datos: unknown): void {
  const contenido = JSON.stringify(datos, null, 2);
  const blob = new Blob([contenido], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = nombre;
  enlace.rel = "noopener";
  document.body.append(enlace);
  enlace.click();
  enlace.remove();
  URL.revokeObjectURL(url);
}
