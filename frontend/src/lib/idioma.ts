import { readStorage, writeStorage } from "./storage";

export const CLAVE_IDIOMA = "vox.idioma";
export const CLAVE_IDIOMA_CONVERSACION = "vox.idioma_conversacion";
export type Idioma = "es" | "en";

export function esIdioma(valor: string | null | undefined): valor is Idioma {
  return valor === "es" || valor === "en";
}

export function idiomaDelNavegador(): Idioma {
  const navegador = typeof navigator !== "undefined" ? navigator.language : "es";
  return navegador.toLowerCase().startsWith("en") ? "en" : "es";
}

export function idiomaInicialInterfaz(): Idioma {
  const guardado = readStorage(CLAVE_IDIOMA);
  return esIdioma(guardado) ? guardado : idiomaDelNavegador();
}

export function persistirIdiomaInterfaz(idioma: Idioma): void {
  writeStorage(CLAVE_IDIOMA, idioma);
}

export function leerIdiomaConversacion(): Idioma | null {
  const guardado = readStorage(CLAVE_IDIOMA_CONVERSACION);
  return esIdioma(guardado) ? guardado : null;
}

export function persistirIdiomaConversacion(idioma: Idioma): void {
  writeStorage(CLAVE_IDIOMA_CONVERSACION, idioma);
}
