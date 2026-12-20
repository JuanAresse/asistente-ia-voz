import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import { readStorage, writeStorage } from "./lib/storage";
import en from "./locales/en.json";
import es from "./locales/es.json";

export const CLAVE_IDIOMA = "vox.idioma";
export type Idioma = "es" | "en";

function esIdioma(valor: string | null): valor is Idioma {
  return valor === "es" || valor === "en";
}

function idiomaInicial(): Idioma {
  const guardado = readStorage(CLAVE_IDIOMA);
  if (esIdioma(guardado)) {
    return guardado;
  }
  const navegador = typeof navigator !== "undefined" ? navigator.language : "es";
  return navegador.toLowerCase().startsWith("en") ? "en" : "es";
}

export function persistirIdioma(idioma: Idioma): void {
  writeStorage(CLAVE_IDIOMA, idioma);
}

function aplicarIdiomaAlDocumento(idioma: string): void {
  if (typeof document !== "undefined") {
    document.documentElement.lang = idioma;
  }
}

const inicial = idiomaInicial();
aplicarIdiomaAlDocumento(inicial);

void i18n.use(initReactI18next).init({
  resources: { es: { translation: es }, en: { translation: en } },
  lng: inicial,
  fallbackLng: "es",
  interpolation: { escapeValue: false },
});

i18n.on("languageChanged", aplicarIdiomaAlDocumento);

export default i18n;
