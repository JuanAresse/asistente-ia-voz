export function localeDe(idioma: string | undefined): string {
  return (idioma ?? "").toLowerCase().startsWith("en") ? "en-US" : "es-ES";
}

export function crearFormatoFecha(idioma: string | undefined): Intl.DateTimeFormat {
  return new Intl.DateTimeFormat(localeDe(idioma), { dateStyle: "medium", timeStyle: "short" });
}

export function formatearNumero(
  valor: number,
  idioma: string | undefined,
  opciones: Intl.NumberFormatOptions = {},
): string {
  return new Intl.NumberFormat(localeDe(idioma), opciones).format(valor);
}
