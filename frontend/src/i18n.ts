import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import en from "./locales/en.json";
import es from "./locales/es.json";

export const IDIOMA_STORAGE_KEY = "vox.idioma";
export type Idioma = "es" | "en";

function initialLanguage(): Idioma {
  try {
    const stored = window.localStorage.getItem(IDIOMA_STORAGE_KEY);
    if (stored === "es" || stored === "en") {
      return stored;
    }
  } catch {
    // Almacenamiento no disponible: se usa el idioma del navegador.
  }
  const browser = typeof navigator !== "undefined" ? navigator.language : "es";
  return browser.toLowerCase().startsWith("en") ? "en" : "es";
}

export function persistLanguage(language: Idioma): void {
  try {
    window.localStorage.setItem(IDIOMA_STORAGE_KEY, language);
  } catch {
    // Sin persistencia: el idioma vive solo en esta pestaña.
  }
}

void i18n.use(initReactI18next).init({
  resources: { es: { translation: es }, en: { translation: en } },
  lng: initialLanguage(),
  fallbackLng: "es",
  interpolation: { escapeValue: false },
});

export default i18n;
